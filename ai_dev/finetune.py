"""Optional developer-only QLoRA experiment. Uses a local HF-format model, not GGUF.
Never reads customer records or modifies the installed application model.
"""
import argparse
import hashlib
import json
from pathlib import Path
from .export_training import examples


def training_rows(tokenizer, max_length=2048):
    """Mask system/user tokens; reject truncated or incompatible templates."""
    for row in examples():
        messages=row['messages']
        prefix=tokenizer.apply_chat_template(messages[:-1], tokenize=True, add_generation_prompt=True)
        full=tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=False)
        if full[:len(prefix)]!=prefix or len(full)<=len(prefix):
            raise ValueError('Chat template cannot safely isolate assistant targets: '+row['id'])
        if len(full)>max_length:
            raise ValueError('Example exceeds context: '+row['id'])
        yield {'input_ids':full,'attention_mask':[1]*len(full),'labels':[-100]*len(prefix)+full[len(prefix):]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',type=Path,required=True,help='Local unquantized Qwen2.5-1.5B-Instruct HF snapshot')
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--epochs',type=int,default=2)
    args=p.parse_args()
    if not args.model.is_dir() or args.output.exists() or not 1<=args.epochs<=5:
        p.error('Provide an existing local model, a new output directory and 1–5 epochs.')
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, Trainer, TrainingArguments, default_data_collator
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    if not torch.cuda.is_available(): p.error('This experimental training recipe requires CUDA.')
    tokenizer=AutoTokenizer.from_pretrained(args.model,local_files_only=True,trust_remote_code=False)
    rows=list(training_rows(tokenizer))
    model=AutoModelForCausalLM.from_pretrained(args.model,local_files_only=True,trust_remote_code=False,
        quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_compute_dtype=torch.float16),device_map={'':0})
    model=prepare_model_for_kbit_training(model)
    model=get_peft_model(model,LoraConfig(r=16,lora_alpha=32,lora_dropout=0.05,target_modules=['q_proj','k_proj','v_proj','o_proj'],task_type='CAUSAL_LM'))
    config=TrainingArguments(output_dir=str(args.output),num_train_epochs=args.epochs,per_device_train_batch_size=1,gradient_accumulation_steps=8,learning_rate=1e-4,logging_steps=1,save_strategy='no',report_to=[],seed=42,fp16=True)
    trainer=Trainer(model=model,args=config,train_dataset=rows,data_collator=default_data_collator)
    trainer.train()
    model.save_pretrained(args.output); tokenizer.save_pretrained(args.output)
    digest=hashlib.sha256(json.dumps(list(examples()),sort_keys=True).encode()).hexdigest()
    (args.output/'experiment.json').write_text(json.dumps({'training_sha256':digest,'examples':len(rows),'epochs':args.epochs,'qualified':False},indent=2),encoding='utf-8')
    print('Experimental adapter saved. Not qualified for deployment.')

if __name__=='__main__': main()
