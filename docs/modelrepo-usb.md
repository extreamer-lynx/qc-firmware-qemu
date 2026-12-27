# Model catalog and USB messaging

These observations come from static analysis of the CorOS 3.1.0 ARM executable. The tests inspect the local ELF. They do not send messages to a device.

## ModelRepo (51)

During the Cortex Control compatibility flow, ZenUI opens its own ModelRepo.xml, processes the contents and prepares data for the host. The sender divides the result into chunks of up to 150,000 bytes. The protobuf descriptor contains action, request_id, is_last_chunk and model_repo_xml. The continuation timer uses a 1,000 ms interval.

The receive dispatcher at 0x239df0 subtracts one from the message type. The table entry for 51 leads directly to the return sequence at 0x239f90. This branch has no XML import handler. The neighboring message types have handlers.

## NewModels (50)

The receiver parses an action, optional request ID and a list of unsigned 32-bit model IDs. The handler at 0xc2db8 recognizes READ and DELETE. It uses the NewModels settings group. READ returns the current IDs. DELETE clears matching entries from the list of new items. No model description or parameter schema travels through that field.

## Reproduce with your own executable

```sh
python3 check-modelrepo-direction.py /path/to/ZenUI
python3 check-newmodels.py /path/to/ZenUI
```

Both scripts check the expected ELF hash before checking instruction words. Their conclusions apply to the matching build only. No live Cortex Control session was captured.
