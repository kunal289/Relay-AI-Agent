# Relay benchmarks

**Median time from the last active audio block to a completed Qt click was 288 ms with concurrent processing and 414 ms with the sequential baseline.** The observed median reduction was 30.5%. Both modes met the one-second target on every click under this definition. From speech onset, neither mode met one second on these clips.

## Results

Each mode ran 44 trials. There were 40 intended clicks and four explicit cancellations. Both delivered 40 correct clicks and zero clicks on the four cancellations. Times below are in milliseconds. The percentile uses the nearest rank and each median uses the middle pair.

| Click trials | n per mode | Concurrent median | Sequential median | Concurrent p95 | Sequential p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| All | 40 | 287.65 | 413.83 | 463.36 | 539.13 |
| Stable grid | 24 | 279.74 | 392.60 | 361.06 | 592.02 |
| Spoken correction | 8 | 281.43 | 416.56 | 552.77 | 468.39 |
| Forced relocation | 8 | 336.95 | 467.06 | 424.10 | 539.13 |

The slowest concurrent click took 552.77 ms. The slowest sequential click took 948.76 ms. The small correction subset has a worse concurrent p95. With only eight observations its p95 is its maximum. Cancellation took a median 262.07 ms to acknowledge concurrently and 286.68 ms sequentially. Cancellations are excluded from click latencies.

| Clock or stage, median across 40 clicks | Concurrent | Sequential |
| --- | ---: | ---: |
| Last active block through decoder finalization | 264.05 | 306.66 |
| Final transcript through final planned point | 9.32 | 80.07 |
| Final plan through click handler return | 8.46 | 8.97 |
| First active block through click handler return | 1,146.44 | 1,284.40 |

Stage medians need not sum to the overall median. Most of the typical concurrent wait comes from the 260 ms endpoint. Shortening that wait risks splitting spoken corrections. On the eight relocation trials per mode the harness moved the grid after planning. Each successful retry had to locate the target again. The original point was never clicked.

## Protocol

- Environment was a shared Debian 13 x86-64 workspace reporting an AMD EPYC 7763 CPU, Python 3.12.16, PyQt6 6.8.1, PocketSphinx 5.0.4 and Tesseract 5.5.0 with English data. Qt ran offscreen. No GPU inference, API calls or artificial network delays.
- Each pass used two FFmpeg Flite voices (slt and rms). Each voice contributed six stable clicks, two corrections, two repeated commands with forced relocation and one cancellation. These are controlled repeats of synthetic inputs. They do not represent 44 independent speakers. The recording and unit tests are separate.
- Each clip was replayed at wall-clock pace in 20 ms blocks with the same 16 kHz PCM, 160 RMS threshold and 13-block silence rule. Both engines were initialized before trials. The concurrent agent could see the panel while listening. The sequential agent buffered the speech and then decoded, captured, read and clicked in order. Both verified the latest pixels before clicking.
- Timing used Python's monotonic performance counter. The reference time is the scheduled end of the final above-threshold block. Delay in feeding that block counts against the agent. The stop time is immediately after the synchronous Qt click handler returns. This includes endpoint wait, final decoding, queueing, OCR if needed, revalidation, retries and dispatch. It excludes microphone hardware, startup, speaker playback, display scanout and downstream application work.
- Runs were ordered concurrent, sequential, sequential, concurrent. Per-pass click medians were 286.30, 430.40, 405.85 and 311.55 ms, respectively. Shared CPU scheduling varied. The result describes these runs and does not guarantee live-device latency. The benchmark does not isolate how much each optimization contributes.

## Frame pressure and cost

The concurrent passes captured 2,416 frames including validation reads, with 48 OCR calls. The sequential passes used 88 captures and 48 OCR calls. Caching let Relay keep looking at the grid without repeatedly reading identical pixels. It did not reduce the total number of OCR calls below this command-triggered baseline. No energy, memory or monetary savings were measured.

A separate stress test presented 120 distinct successive snapshots of a rotating six-button grid over 3.968 seconds. A real OCR worker was deliberately limited to two calls per second. The single slot replaced 111 pending frames. The worker processed nine frames including the newest one and found all six final labels. This is an overload experiment, separate from the latency comparison.

## Reproduction

Follow [setup](README.md), then run the following from the repository root. The first command summarizes the shipped logs. The second replaces the four CSV files with fresh runs. Keep a copy if comparing machines.

```sh
python -m relay.report
python benchmark.py
python -m relay.stress
```

The [raw results](results/) contain both passes for [concurrent](results/concurrent.csv) and [sequential](results/sequential.csv) execution, the [second sequential](results/sequential_2.csv) and [second concurrent](results/concurrent_2.csv) passes, [stress output](results/stress.json) and a separate [demo trace](results/walkthrough.csv). The frames, ocr_runs and replaced columns are cumulative within a process. A cached value of 1 refers to the final plan. For cancellation response_ms ends at the no-action decision.

## What remains unmeasured

The Windows desktop adapter, physical microphone, alternative accents, room noise and unrelated apps require independent testing. A useful next test is recording a live user on their own laptop, including unrelated speech and ambiguous labels, and logging false activations as well as timing. These results cover six single-word labels and one inline revision. They establish no claim about unrestricted desktop tasks.
