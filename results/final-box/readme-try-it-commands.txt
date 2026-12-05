lemonade pull user.Qwen2.5-0.5B-abstain \
    --checkpoint main puranikyashaswinsharma/ferrotensor-qwen2.5-0.5b-toolcall-adapter:Qwen2.5-0.5B-Instruct-Q4_K_M.gguf \
    --checkpoint lora puranikyashaswinsharma/ferrotensor-qwen2.5-0.5b-toolcall-adapter:v2-adapter.gguf \
    --recipe llamacpp

lemonade load user.Qwen2.5-0.5B-abstain

curl -s http://127.0.0.1:13305/api/v1/chat/completions -H 'Content-Type: application/json' -d '{
  "model": "user.Qwen2.5-0.5B-abstain",
  "temperature": 0, "seed": 0, "max_tokens": 768,
  "messages": [{"role": "user", "content": "Calculate the area of a triangle given the base is 10 meters and height is 5 meters."}],
  "tools": [{"type": "function", "function": {
    "name": "determine_body_mass_index",
    "description": "Calculate body mass index given weight and height.",
    "parameters": {"type": "object", "properties": {
      "weight": {"type": "number", "description": "Weight of the individual in kilograms."},
      "height": {"type": "number", "description": "Height of the individual in meters."}},
      "required": ["weight", "height"]}}}]
}'
