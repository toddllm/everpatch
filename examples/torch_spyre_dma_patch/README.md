# torch_spyre DMA Example Patch Pack

This example preserves a demo-only patch for `torch-spyre`:

- inject `spyre_tensor_set_dmpa` / `spyre_tensor_get_dmpa` helper functions
- expose `set_dma_address` / `get_dma_address` pybind exports
- keep edits idempotent via structural block anchors

## Run

```bash
python -m everpatch apply \
  --repo-root /path/to/torch-spyre \
  --patch-root /path/to/everpatch/examples/torch_spyre_dma_patch/patches
```
