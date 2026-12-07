#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ "$(uname -sm)" != "Darwin arm64" ]]; then
  echo "此安装入口适用于 Apple 芯片 Mac。"; exit 1
fi
if [[ ! -x .venv/bin/python ]]; then
  py="$(command -v python3.12 || true)"
  if [[ -z "$py" ]]; then py="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3.12"; fi
  if [[ ! -x "$py" ]]; then echo "需要 Python 3.12。"; exit 1; fi
  "$py" -m venv .venv
fi
.venv/bin/python -m pip install -r requirements.txt
mkdir -p .local/models .local/llama
stage="$(mktemp -d .local/install.XXXXXX)"
trap 'rm -rf "$stage"' EXIT
fetch() {
  curl --fail --location --retry 2 --connect-timeout 15 --output "$2" "$1"
}
if [[ ! -x .local/llama/llama-server ]]; then
  fetch https://github.com/ggml-org/llama.cpp/releases/download/b8400/llama-b8400-bin-macos-arm64.tar.gz "$stage/runtime.tgz"
  echo "d62e6f44fffdb54c35d6ac0bf6d8123c44c590b31053c33f941f5d8d3c5c8420  $stage/runtime.tgz" | shasum -a 256 -c -
  tar -xzf "$stage/runtime.tgz" -C .local/llama --strip-components 1
fi
if [[ ! -f .local/models/qwen.gguf ]]; then
  fetch 'https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf?download=true' "$stage/model"
  echo "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597  $stage/model" | shasum -a 256 -c -
  mv "$stage/model" .local/models/qwen.gguf
fi
if [[ ! -f .local/models/LICENSE ]]; then
  fetch https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/raw/main/LICENSE "$stage/LICENSE"
  mv "$stage/LICENSE" .local/models/LICENSE
fi
echo "安装完成。双击 启动投研助手.command 打开工作台。"
