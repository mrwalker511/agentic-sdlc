#!/usr/bin/env bash
# Start the two local model servers that config/litellm.yaml expects.
# Set LOCAL_FAST_GGUF and LOCAL_CODE_GGUF to your GGUF files first, for example
# a Gemma 4 E4B file for local-fast and a Gemma 4 26B A4B or Qwen file for local-code.
set -euo pipefail

: "${LOCAL_FAST_GGUF:?set LOCAL_FAST_GGUF to a GGUF file}"
: "${LOCAL_CODE_GGUF:?set LOCAL_CODE_GGUF to a GGUF file}"
CTX_FAST="${CTX_FAST:-16384}"
CTX_CODE="${CTX_CODE:-32768}"

llama-server -m "$LOCAL_FAST_GGUF" --alias local-fast --port 8081 -c "$CTX_FAST" &
llama-server -m "$LOCAL_CODE_GGUF" --alias local-code --port 8082 -c "$CTX_CODE" &
wait
