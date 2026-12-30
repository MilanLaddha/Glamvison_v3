# Models: design, training, integration
## Recommendation model (yours to train)
- Inputs: colour score, shape-to-cut score, size gap. Output: three verdicts. Model: random forest.
- Data: collect at least a few hundred human ratings in the CSV format in `train.py`, from several raters and all skin depths. Never label with the built-in rules, or the model only copies them. Use user data only with consent.
- Train with `train.py`; compare its test report against the rules on the same rows before switching.
- Integrate: set `FIT_MODEL_PATH=/path/fit.joblib` and restart the backend.
## Try-on model (IDM-VTON, pretrained)
- Do not train it first. Run the GPU service (`docs/VTON_SERVICE.md`) and set `VTON_SERVICE_URL` and `VTON_SERVICE_TOKEN`.
- Fine-tuning uses the official `train_xl.py` and needs a paired person/garment dataset and large GPU memory. Licence: CC BY-NC-SA 4.0 (non-commercial).

## Worn-garment mode (Any2anyTryon + IDM-VTON)
1. `git clone https://github.com/logn-2024/Any2anyTryon` and follow its environment steps (separate from IDM-VTON).
2. FLUX.1-dev is gated on Hugging Face: accept its non-commercial licence there, then `huggingface-cli login`.
3. Start `ai/vton/service/extractor.py` (command at the top of the file). Set `OFFLOAD=1` if GPU memory runs out.
4. Set `GARMENT_EXTRACT_URL=http://gpu-host:9001` on the backend and restart. The same service token is used.
