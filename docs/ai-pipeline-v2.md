# AI pipeline v2

V2 generation uses only Groq, Gemini, and OpenRouter. The existing V1
Hugging Face model configuration and pipeline are not used by V2.

## V2 stages

| Stage | Integration |
| --- | --- |
| Room understanding | Gemini AI Studio, `gemini-3.8-flash` (`Gemini_TOKEN`) |
| Prompt intelligence | Groq, `openai/gpt-oss-20b` (`Groq_TOKEN`) |
| Image generation | OpenRouter Image API, `recraft/recraft-v4.1-flash-v2:free` (`OpenRouter_TOKEN`) |

Copy `.env.v2.example` values into your local `.env`, or set the three token
variables in Render's environment settings. Model IDs and API URLs can also
be overridden there. These settings are separate from V1's Hugging Face
credentials.

When a room photo is supplied, Gemini analyzes it and Groq incorporates that
analysis into the refined prompt. Without a photo, the V2 pipeline creates a
new room description from the selected room type, style, and prompt. OpenRouter
generates the image from the refined text prompt.
OpenRouter's `:free` image model does not accept reference images, so the output
is a text-guided recreation rather than a direct edit of the uploaded photo.
Free-model availability and rate limits depend on OpenRouter.

V2 returns the generated image without a separate Gemini quality-check call to
reduce latency and avoid failing a completed generation on a post-generation
review.

The Groq request sends an `EldorSketch/1.0` User-Agent. If Groq still returns
HTTP 403 with Cloudflare error 1010, Cloudflare is blocking the request based
on its client signature or source; confirm the configured Groq endpoint and
contact Groq support with the request details rather than changing the API key.

## Free quota and Pro subscription

Each account gets 3 lifetime V2 generation attempts. A queued attempt consumes
one slot, including one that later fails at an AI provider. After the free
allowance, unpaid accounts receive HTTP 402 and the client opens an upgrade
bottom sheet. Pro is USD 12/month through Flutterwave and allows continued
generation while the subscription is active.

Create a monthly USD 12 Flutterwave payment plan, then set
`FLUTTERWAVE_SECRET_KEY`, `FLUTTERWAVE_SECRET_HASH`, and `FLUTTERWAVE_PLAN_ID`
in the backend environment. Set the Flutterwave webhook URL to
`https://<backend-host>/api/v1/payments/flutterwave/webhook`. The checkout
callback verifies transactions with Flutterwave before granting access; the
webhook secret hash is checked before processing recurring successful charges.
Never put the secret key or webhook hash in the Flutter client.

The quota is stored in `users.ai_v2_generations_used`; subscription access
expires at `users.paid_until`. Apply the Alembic migration before deploying.
Missing or failing V2 providers fail the V2 job; they do not silently call the
paid V1 workflow.
