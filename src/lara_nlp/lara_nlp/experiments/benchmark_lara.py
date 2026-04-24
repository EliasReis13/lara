"""Benchmark local para inferencia do modelo LARA."""

import os
from pathlib import Path
from unsloth import FastLanguageModel

def run_benchmark() -> None:
    """Executa benchmark rapido com prompts de validacao manual."""
    workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
    model_path = workspace / "models" / "lara_lora_v2"

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=str(model_path),
        max_seq_length=2048,
        load_in_4bit=True,
    )
    FastLanguageModel.for_inference(model)

    test_prompts = [
        "Bring me a bottle of soda from the pantry.",
        "Find a person in the garage and tell them to come inside.",
        "Go to the laundry room and check if there are clothes in the dryer.",
        "Pick up the toy in the hallway and put it in the box.",
        "Guide the technician from the front door to the server room.",
    ]

    prompt_style = """Below is an instruction that describes a robotics task.
Write a response in JSON format containing "output_yasmin" and "output_bt".

### Instruction:
{}

### Response:
{{"output_yasmin": """

    print("\nINICIANDO BENCHMARK DO MODELO LARA")
    print("=" * 60)

    for i, cmd in enumerate(test_prompts, 1):
        print(f"\nTeste {i}: {cmd}")
        full_prompt = prompt_style.format(cmd)
        inputs = tokenizer([full_prompt], return_tensors="pt").to("cuda")
        outputs = model.generate(**inputs, max_new_tokens=512, use_cache=True)
        response = tokenizer.batch_decode(outputs)
        raw_output = response[0].split("### Response:")[1]
        clean_output = raw_output.replace(tokenizer.eos_token, "").strip()
        final_json = '{"output_yasmin": ' + clean_output
        print(final_json)
        print("-" * 30)

    print("\nBenchmark concluido.")


if __name__ == "__main__":
    run_benchmark()
