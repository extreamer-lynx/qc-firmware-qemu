"""Smoke test the panel and the ARM event without a Tk display or hardware."""
import runpy
import struct
from types import SimpleNamespace
from unittest.mock import Mock, patch

panel = runpy.run_path('encoder-panel.py')
Panel = panel['Panel']
control = Panel.__new__(Panel)
control.vm = Mock()
control.draw = Mock()
control.ready = True
control.position = [0] * 11 + [120]
control.wheel(740, 1)
control.vm.send_encoder.assert_called_with('volume', 11, 125)
control.wheel(740, 100)
control.vm.send_encoder.assert_called_with('volume', 11, 240)
control.wheel(740, -100)
control.vm.send_encoder.assert_called_with('volume', 11, 0)
control.double_click(SimpleNamespace(x=740))
control.vm.send_encoder.assert_called_with('volume', 11, 120)
control.begin(SimpleNamespace(x=740, y=60))
control.drag(SimpleNamespace(y=30))
control.release(None)
control.vm.send_encoder.assert_called_with('volume', 11, 170)
control.wheel(676, -1)
control.vm.send_encoder.assert_called_with('turn', 8, -1)
guest = runpy.run_path('send-encoder-event')
with patch('os.write', return_value=16) as write:
    guest['send_event'](55, 3, 0, 194)
    assert struct.unpack('<iiHHi', write.call_args.args[1])[2:] == (3, 0, 194)
