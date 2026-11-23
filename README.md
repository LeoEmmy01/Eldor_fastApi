# Eldor_fastApi
EldorSketch FastApi backend

## Registration and user profile

`POST /api/v1/auth/register` accepts JSON with `email`, `password`, and an
optional `username`. If omitted, the username defaults to the email address
prefix.

To register and upload a profile picture in one request, use
`POST /api/v1/auth/register-with-profile` as `multipart/form-data` with
`email`, `password`, optional `username`, and optional `profile_picture`
(JPEG, PNG, GIF, or WebP; maximum 5 MB).

After login, `GET /api/v1/auth/me` returns the current user's email, username,
and optional `profile_picture_url`. The picture URL is authenticated and
user-scoped, like other stored files.
