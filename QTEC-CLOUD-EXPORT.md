# Al Noman Portfolio

The source of this project, exported from Qtec Cloud on 2026-11-30.
Stack: A static website of HTML pages.

## What is left out, and why

- .env, .git/: the server's secrets (passwords and keys, which stay on it), installed
  packages and what the app builds or writes while it runs. The build commands below
  make them again.
- The data: the database and uploaded files are not part of the code.

## Running it

It runs in Docker (Docker Engine with the Compose plugin):

```sh
./bin/setup <your-domain> "Al Noman Portfolio"   # writes .env with new secrets
./bin/deploy                                     # builds the image and starts the app
```

The app then answers on http://127.0.0.1:8080; put a web server with HTTPS in front of it.
