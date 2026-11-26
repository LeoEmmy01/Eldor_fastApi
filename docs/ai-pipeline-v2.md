# AI pipeline v2

V2 generation uses only Groq, Gemini, and OpenRouter. The existing V1
Hugging Face model configuration and pipeline are not used by V2.

## V2 stages

| Stage | Integration |
| --- | --- |
| Room understanding | Gemini AI Studio, `gemini-3.8-flash` (`Gemini_TOKEN`) |
| Prompt intelligence | Groq, `llama-3.3-70b-versatile` (`Groq_TOKEN`) |
| Image generation | OpenRouter Image API, `recraft/recraft-v4.1-flash-v2:free` (`OpenRouter_TOKEN`) |
| Quality check | Gemini AI Studio, `gemini-3.8-flash` (`Gemini_TOKEN`) |

Copy `.env.v2.example` values into your local `.env`, or set the three token
variables in Render's environment settings. Model IDs and API URLs can also
be overridden there. These settings are separate from V1's Hugging Face
credentials.

When a room photo is supplied, Gemini analyzes it and Groq incorporates that
analysis into the refined prompt. Without a photo, the V2 pipeline creates a
new room description from the selected room type, style, and prompt. OpenRouter
generates the image from the refined text prompt, and Gemini checks the result.
OpenRouter's `:free` image model does not accept reference images, so the output
is a text-guided recreation rather than a direct edit of the uploaded photo.
Free-model availability and rate limits depend on OpenRouter.

The Groq request sends an `EldorSketch/1.0` User-Agent. If Groq still returns
HTTP 403 with Cloudflare error 1010, Cloudflare is blocking the request based
on its client signature or source; confirm the configured Groq endpoint and
contact Groq support with the request details rather than changing the API key.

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
