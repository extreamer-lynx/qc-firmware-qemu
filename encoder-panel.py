#!/usr/bin/env python3
"""Show the CorOS QEMU screen and inject virtual encoder gestures."""
import json
import math
import os
from pathlib import Path
import queue
import re
import subprocess
import tempfile
import threading
import time
import tkinter as tk
import webbrowser

ROOT = Path(__file__).resolve().parent
WIDTH, HEIGHT = 800, 480
MIN_TOUCH_SECONDS = .15
LABELS = ("A", "B", "C", "D", "E", "F", "G", "H", "BANK ↑", "BANK ↓", "TEMPO", "VOL")
CHANNELS = (0, 1, 2, 3, 4, 5, 6, 7, 9, 10, 8, 11)
VOLUME = 11
PITCH = 64
LOG_TAIL_BYTES = 128 * 1024


def read_log_tail(path):
    with path.open("rb") as log:
        size = log.seek(0, os.SEEK_END)
        log.seek(max(0, size - LOG_TAIL_BYTES))
        data = log.read(LOG_TAIL_BYTES)
    if size > LOG_TAIL_BYTES:
        _, _, data = data.partition(b"\n")
    return data.decode("utf-8", errors="replace")


class Qemu:
    def __init__(self, log, directory):
        self.log_path = Path(log).resolve()
        self.directory = Path(directory)
        self.screen = self.directory / "screen.ppm"
        serial = self.directory / "uart"
        for suffix in (".in", ".out"):
            os.mkfifo(str(serial) + suffix, 0o600)
        self.input = os.open(str(serial) + ".in", os.O_RDWR | os.O_NONBLOCK)
        self.output = os.open(str(serial) + ".out", os.O_RDWR)
        self.events = queue.Queue()
        self.commands = queue.Queue()
        self.frame_lock = threading.Lock()
        self.latest_frame = None
        self.proc = subprocess.Popen(
            [str(ROOT / "run-coros.sh"), "ui-headless"], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, text=True, bufsize=1,
            env={**os.environ, "QC_DSP_SIM": "1", "QC_PERIPHERALS": "1",
                 "QC_PANEL_PIPE": str(serial), "QC_SERIAL_LOG": str(self.log_path)})
        threading.Thread(target=self.serial_reader, daemon=True).start()
        threading.Thread(target=self.qmp_worker, daemon=True).start()

    def serial_reader(self):
        pending = b""
        try:
            while True:
                pending += os.read(self.output, 8192)
                lines = pending.split(b"\n")
                pending = lines.pop()[-8192:]
                for line in lines:
                    if any(tag in line for tag in (b"[qc-panel]", b"Module loading complete", b"[qc-sharc] core=")):
                        self.events.put(("serial", line.decode(errors="replace").strip()))
        except OSError:
            return

    def qmp_worker(self):
        try:
            if not self.proc.stdout.readline():
                raise RuntimeError("QEMU exited during startup.")
            self.qmp("qmp_capabilities")
            next_frame = time.monotonic()
            previous_frame = None
            touch_started = None
            while True:
                delay = max(0, next_frame - time.monotonic())
                try:
                    action, value = self.commands.get(timeout=delay)
                except queue.Empty:
                    action, value = "", None
                if action == "quit":
                    self.qmp("quit")
                    return
                if action == "touch":
                    events, down = value
                    if down is False and touch_started is not None:
                        # Keep press and release in separate guest input cycles.
                        # A quick host click can otherwise arrive in one batch.
                        remaining = MIN_TOUCH_SECONDS - (time.monotonic() - touch_started)
                        if remaining > 0:
                            time.sleep(remaining)
                    try:
                        self.qmp("input-send-event", {"events": events})
                    except RuntimeError as error:
                        self.events.put(("error", str(error)))
                    else:
                        if down is not None:
                            touch_started = time.monotonic() if down else None
                if time.monotonic() >= next_frame:
                    next_frame = time.monotonic() + .15
                    try:
                        self.qmp("screendump", {"filename": str(self.screen)})
                        frame = self.screen.read_bytes()
                    except (RuntimeError, FileNotFoundError):
                        continue
                    if frame != previous_frame:
                        with self.frame_lock:
                            self.latest_frame = frame
                        previous_frame = frame
        except (OSError, RuntimeError, ValueError) as error:
            self.events.put(("error", str(error)))

    def take_frame(self):
        with self.frame_lock:
            frame = self.latest_frame
            self.latest_frame = None
            return frame

    def qmp(self, command, arguments=None):
        message = {"execute": command}
        if arguments is not None:
            message["arguments"] = arguments
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()
        for line in self.proc.stdout:
            response = json.loads(line)
            if "error" in response:
                raise RuntimeError(response["error"]["desc"])
            if "return" in response:
                return response["return"]
        raise RuntimeError("QEMU closed the control channel.")

    def send_encoder(self, gesture, index, steps=0):
        os.write(self.input, f"qc {gesture} {index} {steps}\n".encode("ascii"))

    def touch(self, x, y, down=None):
        axes = [
            {"type": "abs", "data": {"axis": name, "value":
              round(min(max(coord, 0), size - 1) * 32767 / (size - 1))}}
            for name, coord, size in (("x", x, WIDTH), ("y", y, HEIGHT))
        ]
        if down is not None:
            axes.append({"type": "btn", "data": {"button": "left", "down": down}})
        self.commands.put(("touch", (axes, down)))

    def stop(self):
        self.commands.put(("quit", None))
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            self.proc.wait(timeout=5)
        os.close(self.input)
        os.close(self.output)


class Panel:
    def __init__(self, window, vm):
        self.window, self.vm = window, vm
        self.ready = False
        self.log_window = None
        network = {"online": " · QC-QEMU / NAT", "isolated": " · QC-QEMU / isolated"}
        self.window.title("CorOS in QEMU" + network.get(os.environ.get("QC_WIFI"), ""))
        self.window.configure(bg="#151924")
        self.window.resizable(False, False)
        self.view = tk.Canvas(window, width=WIDTH, height=HEIGHT,
                              bg="#0c1018", highlightthickness=0)
        self.view.pack()
        self.image_id = self.view.create_image(0, 0, anchor="nw")
        self.touch_position = None
        self.view.bind("<ButtonPress-1>", self.touch_down)
        self.view.bind("<B1-Motion>", self.touch_move)
        self.view.bind("<ButtonRelease-1>", self.touch_up)
        self.view.bind("<FocusOut>", self.release_touch)
        deck = tk.Frame(window, bg="#151924", padx=12, pady=10)
        deck.pack(fill="x")
        self.status = tk.StringVar(value="Starting CorOS…")
        header = tk.Frame(deck, bg="#151924")
        header.pack(fill="x")
        tk.Label(header, text="Controls", fg="#f1f5ff", bg="#151924",
                 font=("Arial", 15, "bold")).pack(side="left")
        tk.Button(header, text="Log", command=self.show_log).pack(side="right")
        tk.Button(header, text="External preset editor",
                  command=lambda: webbrowser.open((ROOT / "preset-editor.html").as_uri())).pack(side="right")
        tk.Label(deck, text="Click to press  •  Scroll or drag vertically to turn  •  Double-click Volume to reset",
                 fg="#aebbd1", bg="#151924").pack(anchor="w")
        self.knobs = tk.Canvas(deck, width=776, height=88, bg="#151924", highlightthickness=0)
        self.knobs.pack()
        self.knobs.bind("<Double-Button-1>", self.double_click)
        self.position = [0] * len(LABELS)
        self.position[VOLUME] = 120
        self.press = None
        self.knobs.bind("<MouseWheel>", self.scroll)
        self.knobs.bind("<Button-4>", lambda event: self.wheel(event.x, 1))
        self.knobs.bind("<Button-5>", lambda event: self.wheel(event.x, -1))
        self.knobs.bind("<ButtonPress-1>", self.begin)
        self.knobs.bind("<B1-Motion>", self.drag)
        self.knobs.bind("<ButtonRelease-1>", self.release)
        tk.Label(deck, textvariable=self.status, fg="#9ed8ff", bg="#151924",
                 anchor="w").pack(fill="x")
        self.dsp_status = tk.StringVar(value="Virtual SHARC · Waiting for modules")
        if os.environ.get("QC_MODELREPO"):
            tk.Label(deck, textvariable=self.dsp_status, fg="#88e5ba", bg="#151924",
                     anchor="w").pack(fill="x")
        self.draw()
        self.window.after(30, self.update)

    def show_log(self):
        if self.log_window is not None and self.log_window.winfo_exists():
            self.log_window.lift()
            self.refresh_log()
            return
        self.log_window = tk.Toplevel(self.window)
        self.log_window.title("CorOS log")
        toolbar = tk.Frame(self.log_window, padx=10, pady=8)
        toolbar.pack(fill="x")
        tk.Button(toolbar, text="Refresh", command=self.refresh_log).pack(side="left")
        tk.Button(toolbar, text="Copy path", command=self.copy_log_path).pack(side="left")
        tk.Label(toolbar, text=str(self.vm.log_path)).pack(side="left", padx=8)
        body = tk.Frame(self.log_window)
        body.pack(fill="both", expand=True)
        scrollbar = tk.Scrollbar(body)
        scrollbar.pack(side="right", fill="y")
        self.log_text = tk.Text(body, width=98, height=26, wrap="word",
                                font="TkFixedFont", yscrollcommand=scrollbar.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        scrollbar.config(command=self.log_text.yview)
        self.refresh_log()

    def refresh_log(self):
        try:
            content = read_log_tail(self.vm.log_path)
        except FileNotFoundError:
            content = "Waiting for the QEMU log."
        except OSError as error:
            content = f"Could not read the log. {error}"
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.insert("1.0", content)
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def copy_log_path(self):
        self.log_window.clipboard_clear()
        self.log_window.clipboard_append(str(self.vm.log_path))

    def touch_down(self, event):
        self.view.focus_set()
        self.release_touch()
        self.touch_position = (event.x, event.y)
        self.vm.touch(*self.touch_position, True)

    def touch_move(self, event):
        if self.touch_position is not None:
            self.touch_position = (event.x, event.y)
            self.vm.touch(*self.touch_position)

    def touch_up(self, event):
        if self.touch_position is not None:
            self.touch_position = (event.x, event.y)
            self.release_touch()

    def release_touch(self, _event=None):
        if self.touch_position is not None:
            self.vm.touch(*self.touch_position, False)
            self.touch_position = None

    def draw(self):
        self.knobs.delete("all")
        for index, label in enumerate(LABELS):
            x, y = 36 + PITCH * index, 32
            color = "#78d5fb" if self.ready else "#596781"
            if index == VOLUME:
                label = f"VOL {round(self.position[index] / 2.4)}%"
                if self.ready:
                    color = "#63e6ae"
            self.knobs.create_oval(x - 22, y - 22, x + 22, y + 22,
                                   fill="#26384f", outline=color, width=2)
            angle = math.radians((self.position[index] / 240 * 270 - 225)
                                 if index == VOLUME else self.position[index] * 18 - 90)
            self.knobs.create_line(x, y, x + 15 * math.cos(angle), y + 15 * math.sin(angle),
                                   fill=color, width=3)
            self.knobs.create_text(x, 70, text=label, fill="#f1f5ff")

    @staticmethod
    def index(x):
        return (x - 4) // PITCH if 4 <= x < 4 + PITCH * len(LABELS) else None

    def send(self, gesture, index, steps=0):
        if not self.ready:
            return
        try:
            if index == VOLUME:
                if gesture == "tap":
                    return
                position = max(0, min(240, self.position[index] + steps))
                if position == self.position[index]:
                    return
                self.vm.send_encoder("volume", VOLUME, position)
                self.position[index] = position
            else:
                self.vm.send_encoder(gesture, CHANNELS[index], steps)
                self.position[index] = (self.position[index] + steps) % 20
            self.draw()
        except OSError as error:
            self.status.set(str(error))

    def wheel(self, x, steps):
        index = self.index(x)
        if index is not None:
            self.send("turn", index, steps * 5 if index == VOLUME else steps)

    def scroll(self, event):
        steps = max(1, min(8, abs(event.delta) // 120))
        if event.delta:
            self.wheel(event.x, steps if event.delta > 0 else -steps)

    def double_click(self, event):
        if self.index(event.x) == VOLUME:
            self.press = None
            self.send("turn", VOLUME, 120 - self.position[VOLUME])
        else:
            self.begin(event)

    def begin(self, event):
        index = self.index(event.x)
        if index is not None:
            self.press = (index, event.y, False)

    def drag(self, event):
        if self.press is not None:
            index, y, moved = self.press
            pitch = 3 if index == VOLUME else 12
            steps = max(-127, min(127, int((y - event.y) / pitch)))
            if steps:
                self.send("turn", index, steps * 5 if index == VOLUME else steps)
                self.press = (index, y - steps * pitch, True)

    def release(self, _event):
        if self.press is not None:
            index, _, moved = self.press
            if not moved:
                self.send("tap", index)
            self.press = None

    def update(self):
        frame = self.vm.take_frame()
        if frame is not None:
            self.frame = tk.PhotoImage(data=frame, format="PPM")
            self.view.itemconfigure(self.image_id, image=self.frame)
        try:
            while True:
                kind, value = self.vm.events.get_nowait()
                if kind == "error":
                    self.status.set(value)
                elif match := re.search(
                        r"\[qc-sharc\] core=(\d+) slot=(\d+) model=(\d+) op=(\w+) (.+)", value):
                    core, slot, model, op, detail = match.groups()
                    if model in ("14000", "12000"):
                        self.dsp_status.set(
                            f"Virtual SHARC {int(core)+1} · Slot {slot} · Model {model} · {detail}")
                elif "Module loading complete" in value and not self.ready:
                    self.ready = True
                    self.status.set("Controls ready")
                    self.draw()
                elif match := re.search(r"accepted volume 11 (\d+)\.", value):
                    self.status.set(f"Volume · {round(int(match[1]) / 2.4)}%")
                elif match := re.search(r"\[qc-panel\] accepted (tap|turn) (\d+) (-?\d+)\.", value):
                    gesture, index, steps = match.groups()
                    if int(index) in CHANNELS:
                        name = LABELS[CHANNELS.index(int(index))]
                        self.status.set(f"{name} · " + ("press" if gesture == "tap" else f"turn {int(steps):+}"))
                elif "unavailable" in value:
                    self.status.set("Control unavailable in CorOS")
        except queue.Empty:
            pass
        self.window.after(30, self.update)


def main():
    window = tk.Tk()
    with tempfile.TemporaryDirectory(prefix="qc-panel-") as directory:
        vm = Qemu(ROOT / "panel-serial.log", directory)
        try:
            Panel(window, vm)
            window.mainloop()
        finally:
            vm.stop()


if __name__ == "__main__":
    main()
