# Visual Trade Capture

A local proof of concept that turns **fictional** trade chat negotiations into structured draft tickets. It demonstrates screenshot capture, multimodal extraction, deterministic validation, and a JWE encrypted deep link between a generic conversation simulator and a mock booking screen.

This is a technical demonstration. It does not connect to a trading system and cannot execute trades.

## Run locally

Requires Python 3.11 or newer. Ollama is configured for the local `gemma4:12b-mlx` model in `.env.example`. From the repository directory, copy the example config and run:

```sh
cp .env.example .env
./run.sh
```

The script creates `.venv`, installs the small dependency set, and starts the app at [http://localhost:8000](http://localhost:8000). Make sure Ollama is running and the model is available (`ollama pull gemma4:12b-mlx` if needed). Ollama's local OpenAI-compatible endpoint accepts chat completions, base64 image content, and JSON mode; this app sends no API key to it. Ollama documents this compatibility layer as experimental, so it can change. See the [Ollama compatibility docs](https://ollama.readthedocs.io/en/openai/). The local RSA development private key is generated under `keys/` on first launch and is ignored by Git.

To run without a model, change `EXTRACTION_PROVIDER=mock` in `.env`. The deterministic mock needs no API key and exercises the full transport and ticket flow.

## Demonstrate the flow

1. Choose a fictional scenario from the conversation list.
2. Capture the visible simulated conversation, share a screen region, upload an image, or paste a clipboard image.
3. Select **Extract trade** and review the trade status, fields, source evidence, unresolved terms, and validation warnings.
4. Select **Open trade ticket**. The app creates a JWE link that expires in five minutes by default.
5. Review or edit the draft fields in the destination screen. **Accept demo ticket** only displays an in-page confirmation; it makes no external request.

The deterministic provider uses the selected scenario's known synthetic answer; it does not interpret an uploaded image. Its purpose is to make the end-to-end transport reproducible without a model credential. The provider badge identifies this mode. In Ollama mode, the captured image is sent to your local Ollama server without being saved by this app.

## Other multimodal providers

The optional remote adapter accepts an OpenAI-compatible Chat Completions endpoint with image input and JSON mode. It validates the returned JSON against the Pydantic schema. Endpoint and model are configurable. Copy `.env.example` to `.env`, set the endpoint, model and key, and switch the provider:

```dotenv
EXTRACTION_PROVIDER=openai_compatible
LLM_BASE_URL=https://your-provider.example/v1
LLM_API_KEY=your-key
LLM_MODEL=your-multimodal-model
```

The example values are placeholders. The app does not ship credentials. The endpoint must support a compatible `/chat/completions` request with JSON mode and multimodal `image_url` content. Provider behavior and data handling depend on the endpoint you configure.

## Benchmark

[`data/benchmark.json`](data/benchmark.json) contains 30 generated synthetic conversations with known trade labels, including FX spot, forwards, swaps, interest rate swaps, multiple trades, an amendment, indicative-only and cancelled negotiations, conflicting or missing fields, ambiguous direction, and embedded prompt-injection text. Regenerate it after installing dependencies with:

```sh
./.venv/bin/python scripts/generate_benchmark.py
```

For measured provider results, start the app with a non-mock provider and run:

```sh
./.venv/bin/python scripts/benchmark.py
```

The runner records exact field, numeric, direction, agreement, false-positive, multiple-trade, latency, and encrypted payload-size metrics. It refuses to treat deterministic mock answers as benchmark measurements. Cost is reported only when the provider returns token usage and both per-million token prices are configured in `.env`; otherwise it is `null`, not guessed.

To compare multimodal input with OCR plus text, provide a directory containing a synthetic source image named `<scenario-id>.png` (or `.jpg`, `.jpeg`, `.webp`) for each case, install the Tesseract command-line program, then run:

```sh
./.venv/bin/python scripts/benchmark.py --images-dir ./benchmark-images
```

This runs image-only multimodal extraction and Tesseract OCR followed by text extraction over the same cases. Images are optional and are not checked into this repository. The runner writes measured output to an ignored `benchmark-results/` path. **No benchmark has been run or claimed in this repository.** Untested adversarial scenarios remain labeled in the dataset and should be evaluated against each chosen provider.

## Architecture

```mermaid
flowchart LR
  A[Scenario simulator] --> B[Browser capture<br/>upload, paste, region]
  B --> C{Extraction provider}
  C -->|default| D[Deterministic synthetic fixture]
  C -->|configured| E[Multimodal model adapter]
  D --> F[Pydantic canonical schema]
  E --> F
  F --> G[Deterministic validation]
  G --> H[Backend creates JWE<br/>RSA-OAEP-256 + A256GCM]
  H --> I[Semantic link<br/>ciphertext in URL fragment]
  I --> J[Ticket page removes fragment]
  J -->|POST ciphertext| K[Destination backend decrypts<br/>and validates]
  K --> L[Editable demo ticket<br/>human review]
```

## Security notes and threat model

- The app is vendor-agnostic at the UI and data model layer. The optional adapter uses a configurable OpenAI-compatible HTTP shape.
- Trade data is held in browser memory and request memory only. There is no database, application-level trade file, queue, or retained screenshot.
- Screenshots are processed in the browser and sent only when an extraction request is made. The mock provider ignores screenshot contents and returns the selected fixture. A configured model provider receives the image and may process it under that provider's own terms.
- The destination keeps its private development key on the backend. The key is generated locally under `keys/` and excluded from version control. Do not reuse it outside local development.
- The handoff uses compact JWE with `RSA-OAEP-256` and `A256GCM`. The encrypted envelope has a destination, schema version, issue and expiry times, and request ID. The frontend removes the URL fragment immediately and POSTs the ciphertext to its backend.
- JWE authentication rejects tampering, and the backend rejects malformed, expired, overlong, or incorrectly addressed envelopes. The request ID is recorded in the envelope but there is no replay store, so a still-valid link can be replayed.
- Public-key encryption provides confidentiality, **not sender identity**. Anyone with the public key can create a confidential JWE. There is no user binding, source authentication, login, or authorization layer; the API remains a local demonstration endpoint and must not be exposed as a production booking service.
- The private key is stored on the local development machine. A compromised machine or backend can expose decrypted ticket data. The app uses localhost HTTP for the demo, so it assumes a trusted local machine and does not protect against other local processes or a hostile host.
- The browser capture and configured model endpoint are trust boundaries. Screenshot content is untrusted and may contain prompt injection; the model prompt says to ignore embedded instructions, and the app executes no source content. If a real provider is configured, that provider receives the image and its own processing terms apply.
- Screenshot content is untrusted. Model instructions explicitly say to ignore embedded instructions, and extraction never invokes tools or executes source content. Deterministic validation does not silently repair missing or conflicting economics.
- Only synthetic counterparties and conversations are included. The app has no source-application API or MCP dependency. Use screen capture only where you have permission; it does not defeat screenshot restrictions or access controls.
- Do not connect this project to a live booking or execution system. Any production use needs separate review for licensing, privacy, information security, retention, operational risk, and model governance.

## Tests

Automated tests cover decimal serialization, deterministic trade checks, duplicate detection, JWE algorithms, Ollama request shape, round-trip decryption, expiry, and tamper rejection. Run them with:

```sh
./.venv/bin/pytest
```

## License

No license file is included. Repository owner approval is needed before selecting an open-source license.
