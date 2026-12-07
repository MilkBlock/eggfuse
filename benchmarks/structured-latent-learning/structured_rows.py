"""Ordered, lossless-at-input record chunks; encoder and downstream parameter budget unchanged."""
from functools import lru_cache
import math
import torch


@lru_cache(8192)
def chunk_features(text):
    # Canonical JSON already preserves Recipe instruction order, REF identity and field names.
    # Keep sixteen bytes per row. 0 is padding; byte values 0..255 become 1..256.
    raw = text.encode('utf-8')
    data = torch.tensor([x + 1 for x in raw], dtype=torch.float32)
    chunks = torch.zeros(max(1, (len(raw) + 15) // 16), 16)
    chunks.view(-1)[:len(data)] = data / 256
    pos = torch.arange(len(chunks), dtype=torch.float32)[:, None]
    freq = torch.exp(torch.arange(0,112,2)*(-math.log(10000)/112))
    position = torch.stack(((pos*freq).sin(),(pos*freq).cos()),dim=-1).flatten(1)
    return torch.cat((chunks, position),dim=1)


def ordered_records(model, texts):
    # Reuse identical records within this differentiable call. Only raw input features
    # persist across Adam steps. Every consumer contributes to the same encoded row.
    unique = dict.fromkeys(texts)
    indices = {text:i for i,text in enumerate(unique)}
    anchor = model.controls.weight
    rows = [chunk_features(text).to(anchor) for text in unique]
    if anchor.size(1)>128:
        rows=[torch.nn.functional.pad(row,(0,anchor.size(1)-128)) for row in rows]
    lengths = torch.tensor([len(r) for r in rows],device=anchor.device)
    padded = torch.nn.utils.rnn.pad_sequence(rows,batch_first=True)
    mask = torch.arange(padded.size(1),device=anchor.device)[None,:] >= lengths[:,None]
    hidden = model.encoder(padded,src_key_padding_mask=mask)
    encoded = hidden.masked_fill(mask[:,:,None],0).sum(dim=1)/lengths[:,None]
    return encoded[[indices[t] for t in texts]]
