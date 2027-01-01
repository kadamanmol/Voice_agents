#!/bin/sh
# Download the speech models the worker needs. Usage: sh apps/worker/get_models.sh FOLDER
set -eu
from=https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models
mkdir -p "$1"
cd "$1"
curl -fL -o silero_vad.onnx "$from/silero_vad.onnx"
curl -fL "$from/sherpa-onnx-whisper-small.tar.bz2" | tar -xj
