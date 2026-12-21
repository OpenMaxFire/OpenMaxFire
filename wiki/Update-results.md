# The update stopped. Did it write anything?

**Read the last completed step before considering another update.** A lost reply can leave the result uncertain even when the new firmware number appears. Keep the original backup, the planned result and the exact message. Leave a controller with uncertain settings or program contents out of service.

| Last message or observation | What it means |
| --- | --- |
| **No firmware data sent** | This attempt stopped before the program transfer. A USB connection alone cannot confirm loader entry. |
| **A program block was sent but no acknowledgement arrived** | The computer cannot tell what that block changed. A later successful operation is a separate event. |
| **Stock blocks acknowledged** | The loader replied to the expected requests. The application and stored settings still need independent checks. |
| **CR00 missing** | An application identity read failed. The message alone cannot tell you if the checksum is wrong. |
| **Firmware 2.71, expected 07, stored unknown** | The software knows which layout belongs to 2.71. It has not established the stored layout. Missing data is different from a confirmed mismatch. |
| **Stored 04, expected 07** | The stored settings describe an older layout. A checksum can be correct for that older layout. |
| **Checksum invalid** | The saved checksum and the covered bytes disagree. Recomputing the checksum alone could validate the wrong data. |
| **Program verified, reconnect failed** | The programmer's result stands. The running application has not answered a new session. Repeating a write just to reconnect risks losing evidence. |

## What happened in real examples?

**An update followed by a failed read.** On the 2.70 → 2.71 test, all 489 application blocks were acknowledged. Both versions use 07. The settings scan stopped after 39 bytes. Three later settings snapshots matched. No complete independent program read was available before the next change.

**A confirmed program with the old settings.** On one 2.02 → 2.70 trial, J5 matched all 8,192 program words. A missing settings reply and a second gap stopped the process before the first settings write. The old 04 settings accounted for 57 differences from the planned image. A different attempt changed the data but retained the two old checksum bytes.

## Why keep the error after a successful retry?

A read can be checked again. Repeating a programming request with an unknown outcome is a new operation. In one study, 1,178 of 1,186 settings reads matched, yet only two of ten scans finished. A single reply for the wrong address is enough to invalidate a scan. Software models reproduced one possible timing problem. The physical cause remains open.

[Connection problems](Connection-problems.md) · [After an update](After-an-update.md) · [Preview bench evidence](../docs/app/preview-bench-20261220.md) · [Serial investigation](../docs/research-record/serial-lab.md) · [All guides](Home.md)
