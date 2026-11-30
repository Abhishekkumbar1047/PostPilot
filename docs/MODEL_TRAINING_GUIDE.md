# Model Training Guide — PostPilot AI

## 1. Objective

Fine-tune an open-weight instruction-following LLM locally using **PyTorch**, **Hugging Face Transformers**, and **PEFT (LoRA / QLoRA)** so that it internalizes LinkedIn post structure, persona voice, hook cadence, and formatting rules without needing few-shot examples in the prompt.

---

## 2. Recommended Base Models

| Model | Parameters | 4-bit QLoRA VRAM (Train) | Notes |
| :--- | :--- | :--- | :--- |
| `meta-llama/Llama-3.2-3B-Instruct` | 3B | ~6–8 GB | Primary recommended balance of speed & quality |
| `Qwen/Qwen2.5-3B-Instruct` | 3B | ~6–8 GB | Strong instruction & formatting adherence, no gated license |
| `meta-llama/Llama-3.1-8B-Instruct` | 8B | ~12–16 GB | Higher ceiling for nuance on 16GB+ GPUs |

---

## 3. Training Configuration (QLoRA / LoRA)

### 3.1 Quantization (`bitsandbytes`)
- `load_in_4bit = True`
- `bnb_4bit_quant_type = "nf4"`
- `bnb_4bit_compute_dtype = torch.bfloat16` (or `float16` on older GPUs)
- `bnb_4bit_use_double_quant = True`

### 3.2 LoRA Hyperparameters (`peft.LoraConfig`)
- `r = 16` (rank)
- `lora_alpha = 32`
- `lora_dropout = 0.05`
- `target_modules = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]`
- `task_type = "CAUSAL_LM"`

### 3.3 SFT Training Hyperparameters
- **Trainer:** `trl.SFTTrainer` / `transformers.Trainer`
- **Epochs:** `3` (with validation loss monitoring & best-checkpoint selection)
- **Learning Rate:** `2e-4` with cosine decay and `warmup_ratio = 0.05`
- **Batch Size:** `per_device_train_batch_size = 2` with `gradient_accumulation_steps = 8` (effective batch size = 16)
- **Max Sequence Length:** `1024` tokens
- **Optimizer:** `paged_adamw_8bit`

---

## 4. Instruction Formatting

Training examples are formatted using the base model's chat template with loss masking on the prompt tokens (computing cross-entropy loss **only** on the assistant's LinkedIn post response):

```text
<|system|>
You are PostPilot AI. Write authentic, scannable LinkedIn posts tailored to the requested persona and formatting rules.
<|user|>
Persona: Staff Software Engineer (analytical, candid, concise)
Hook Style: contrarian_observation
Format: technical_breakdown
Target Length: medium
Topic: Reducing P99 latency in FastAPI async database pools
Key Points:
- Connection pool exhaustion caused tail spikes
- Tuning pool_size and max_overflow stabilized P99
<|assistant|>
{post_content}
```

---

## 5. Training Workflow & Artifacts

1. **Verify Dataset Splits:** Ensure `ml/datasets/processed/train.jsonl` and `val.jsonl` exist.
2. **Run Training:** Execute `python ml/training/train_lora.py --config ml/training/configs/qlora_3b.yaml`.
3. **Output Artifacts (`ml/artifacts/adapters/postpilot-lora-v1/`):**
   - `adapter_config.json`
   - `adapter_model.safetensors`
   - `tokenizer_config.json` / `tokenizer.json`
   - `training_metrics.json` (train/val loss curves, epoch timings, hardware info)
4. **Inference Loading:** The FastAPI `LocalLoRAService` loads the base model + `PeftModel.from_pretrained(base_model, adapter_path)` and switches to `model.eval()`.
