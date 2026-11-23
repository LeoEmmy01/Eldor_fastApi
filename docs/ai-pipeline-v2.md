# AI pipeline v2

V2 is the free generation workflow at `/api/v2/generations`. Each processing
stage has its own module under `app/ai/pipelines/v2/`. V2 does not use Hugging
Face credentials or V1 model settings. It uses provider/stage-specific
environment tokens such as `Groq_TOKEN` and `Gemini_TOKEN`. The V1 processing
pipeline itself is unchanged, but its generation route is gated so users
cannot bypass the V2 quota or paid-plan check by calling
`/api/v1/generations` directly.

## V2 stages

| Stage | Integration |
| --- | --- |
| Prompt intelligence | Groq chat completions (`Groq_TOKEN`, `GROQ_MODEL`, `GROQ_API_URL`) |
| Room understanding | Gemini AI Studio (`Gemini_TOKEN`, `GEMINI_MODEL`, `GEMINI_API_URL`) |
| Object detection | Configurable Grounding DINO API (`GroundingDINO_TOKEN`, `GROUNDING_DINO_MODEL`, `GROUNDING_DINO_API_URL`) |
| Segmentation | Configurable SAM 2 API (`SAM2_TOKEN`, `SAM2_API_URL`) |
| Depth estimation | Configurable Depth Anything API (`DepthAnything_TOKEN`, `DEPTH_ANYTHING_API_URL`) |
| Image generation | Configurable Flux API (`Flux_TOKEN`, `FLUX_MODEL`, `FLUX_API_URL`) |
| Inpainting | Configurable image-editing API (`Inpainting_TOKEN`, `INPAINTING_API_URL`) |
| Upscaling | Configurable Real-ESRGAN API (`RealESRGAN_TOKEN`, `REALESRGAN_API_URL`) |
| Quality check | OpenRouter vision model (`OpenRouter_TOKEN`, `QUALITY_VISION_MODEL`, `OPENROUTER_API_URL`) |

Copy the variables from `.env.v2.example` into `.env` locally and add the same
variables in Render. Set tokens, model IDs, and image service URLs for your
free-tier providers. Merge these settings into your existing `.env`; do not
replace the V1 Hugging Face credentials.

The configured image endpoints use JSON requests with base64 image data.
Grounding DINO returns `{"objects":[...]}`, SAM 2 returns
`{"mask":"<base64>"}`, and image-producing endpoints return raw image bytes
or `{"image":"<base64>"}`. Configure compatible endpoints or adapt the
corresponding stage module to the provider's API.

## Free quota and paid V1

Each account gets 3 lifetime V2 generation attempts. A queued attempt consumes
one slot, including one that later fails at an AI provider. After the free
allowance, unpaid accounts receive HTTP 402 with an upgrade message. If an
account's `is_paid` flag is enabled, subsequent generation requests use the
existing V1 paid workflow. No payment collection or automatic upgrade is
implemented; an administrator must set the paid flag after verifying payment.

The quota is stored in `users.ai_v2_generations_used`; paid entitlement is
stored in `users.is_paid`. Apply the Alembic migration before deploying this
change. Missing or failing V2 providers fail the V2 job; they do not silently
call the paid V1 workflow.
