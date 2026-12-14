# DOC-023: experimental AI training

The development corpus has 32 training examples and 34 holdout cases. The new laboratory scenarios are authored fictional examples, not customer documents. Holdout scenarios test related concepts, so they are not evidence of generalization to unfamiliar laboratories. Review replies manually; keyword checks are not semantic certification.

Run the installed model benchmark with the application closed:

    python -m ai_dev.benchmark --mode local --split holdout --threads 6 --context 4096 --output runtime/ai-doc023-baseline.json
    python -m ai_dev.export_training --output runtime/ai-doc023-training.jsonl

The optional `ai_dev.finetune` command is a developer-only QLoRA experiment. Use a separate training environment with compatible CUDA PyTorch, transformers, peft, accelerate and bitsandbytes. Obtain an authorized local Hugging Face-format Qwen2.5-1.5B-Instruct snapshot (not the existing GGUF). Review upstream model licenses. No training dependency is required by the commercial application.

    python -m ai_dev.finetune --model <local-hf-model-directory> --output <new-adapter-directory>

This recipe is not GPU-qualified yet. It masks non-assistant tokens and writes an experimental adapter, not a deployable GGUF. Do not promote it without independent evaluation, conversion and regression testing. The corpus is too small for production fine-tuning; expand with reviewed and authorized examples first. The installed model is not changed.
