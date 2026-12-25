# Relay architecture

Relay answers a narrow computer-use question. Can a spoken instruction select the correct on-screen label even if the layout moves before the click? The local lab uses a real Qt widget tree as a test application. A separate adapter targets a rectangular area of a Windows desktop. Both use the same speech decoder, pixel reader and planning logic.

## Data flow

```mermaid
flowchart TD
    A[Mic or paced WAV] --> B[Energy gate and streaming ASR]
    B -->|partial| T[Telemetry]
    B -->|new speech| G[Intent generation]
    B -->|final| C[Strict command parser]
    C -->|complete| P[Planner]
    D[Screen capture] --> E[Single latest frame]
    E --> F[OCR on changed pixels]
    F --> P
    P --> Q[Point and source pixels]
    Q --> V[Validate just before dispatch]
    G --> V
    D --> V
    V -->|same frame and current intent| X[Click]
    V -->|changed| E
    V -->|expired or superseded| H[Hold]
```

### Observe

The Qt timer samples a 720 × 226 queue panel at roughly 30 Hz. It also captures at command submission and validation. The agent receives grayscale pixels and dimensions. The transcript display sits outside the region so it cannot become its own click target. The Windows adapter reads the green channel of an MSS capture as a cheap brightness approximation for neutral UI text. Coloured text may need a luminance conversion.

A condition variable protects one latest frame and one pending intent. New pixels replace an unconsumed frame. At most one image is in OCR at a time. A cached word list is valid only for an identical frame, including geometry and context. A changed panel invalidates that reading. Full byte equality avoids threshold tuning and hash collisions at this small size. Animations increase OCR load, so a small, stable region matters.

### Listen

PocketSphinx loads its local English acoustic model once. A JSGF grammar restricts recognition to the supplied labels, three verbs, one optional correction and cancellation. The input is 16 kHz mono PCM in 20 ms blocks. Eight blocks of pre-roll preserve quiet consonants. A block with RMS amplitude of at least 160 starts speech and advances the intent generation. The synthetic replay and desktop adapter use 13 quiet blocks. The live Qt lab defaults to 22 quiet blocks (440 ms) and optionally accepts one phrase per F8 hold. The limit on a single utterance is about eight seconds.

Partials drive the live display only. For “click network no click printer”, the final parser returns printer. A new utterance invalidates a pending older plan. A pause beyond the configured silence limit can split a correction into two commands in automatic mode. A completed OS click cannot be retracted. A constrained grammar can still force unrelated speech into a valid phrase. The microphone queue is bounded and an overrun stops the run.

### Infer

The OCR worker owns a Tesseract 5 reader in sparse-text mode. Linux uses its persistent C API when available. The CLI fallback launches Tesseract on demand and can be slower. Each returned word includes its centre point and confidence. A requested label must be a unique whole word with OCR confidence of at least 70. Missing, duplicate and low-confidence matches produce no click. There is no inference API, screenshot upload or remote model.

### Execute

The UI event loop handles sampling and dispatch as independent, short tasks. Blocking speech and OCR work run in separate threads. The executor rejects superseded intents and results older than 1.5 seconds from the last active block. When pixels differ it discards the old point and allows up to two replans. A result may be dropped even if an unrelated pixel changed. A final check narrows the timing race without making screen capture and OS input atomic.

In the lab, Qt hit-tests the computed point and QTest sends a mouse click. The actual button handler updates a ticket and appends a record. Only the evaluation harness compares that record to the expected target. The planner never receives a button name from Qt, a widget handle, a fixture filename or an expected coordinate. Moving-target trials deliberately rotate the grid after the first plan. The planner is given no hint about the new order.

The Windows adapter locks to a foreground window, checks the window underneath the point, and defaults to preview. Dispatch additionally requires the execution flag and F8 held from speech onset. A second capture after pointer movement can veto hover changes. Escape or loss of focus ends the loop. Use a disposable test window. These checks cannot establish the semantic safety of an arbitrary button.

## Scheduling comparison

Both versions share the same decoder, grammar, audio blocks, endpoint, OCR implementation and validation. In sequential mode audio blocks accumulate until the endpoint. Only then does decoding run, followed by a screenshot, OCR, validation and dispatch. In concurrent mode speech decoding overlaps speech and OCR overlaps listening. This shifts work ahead of the endpoint while preserving final-only action. See [the measurements](BENCHMARKS.md).

## Source map

| Path | Responsibility |
| --- | --- |
| relay/speech.py | Wave pacing, microphone, endpoint and grammar |
| relay/core.py | Parsing, latest frame, planning and guards |
| relay/ocr.py | Tesseract bindings and TSV parsing |
| relay/ui.py and relay/run.py | Test surface, controller, perturbations and timing |
| relay/desktop.py | Windows capture, preview and gated click |
| relay/record.py | Timestamped Qt capture and synchronized audio mux |
| relay/report.py and relay/stress.py | Statistics and overload experiment |
| tests/test_agent.py | Guard, voice and visual integration tests |
