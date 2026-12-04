"""A shared BERT encoder with independent BIO heads for overlapping spans."""

import logging
from collections import defaultdict
from dataclasses import dataclass

import torch
from torch import nn
from transformers import BertModel, BertPreTrainedModel

TAGS = ("O", "B", "I")
LOG = logging.getLogger(__name__)


class BertForSkillSpans(BertPreTrainedModel):
    def __init__(self, config):
        super().__init__(config)
        self.bert = BertModel(config, add_pooling_layer=False)
        self.dropout = nn.Dropout(config.hidden_dropout_prob)
        self.classifier = nn.Linear(config.hidden_size, 6)
        self.post_init()

    def forward(self, input_ids, attention_mask, labels=None):
        encoded = self.bert(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        logits = self.classifier(self.dropout(encoded)).reshape(*encoded.shape[:2], 2, 3)
        if labels is None:
            return logits
        weights = logits.new_tensor([1.0, self.config.inside_weight, self.config.inside_weight])
        return nn.functional.cross_entropy(logits.reshape(-1, 3), labels.reshape(-1),
                                           weight=weights, ignore_index=-100)


@dataclass
class Window:
    item: int
    ids: list[int]
    first: list[tuple[int, int]]
    labels: list[tuple[int, int]]


def encode(tokenizer, inputs, max_length, tag_layers=None):
    tokens = tokenizer(inputs, is_split_into_words=True, add_special_tokens=False, truncation=False)
    capacity = max_length - 2
    if capacity < 4:
        raise ValueError("window must allow room for text and special tokens")
    output = []
    replacements = 0
    for index, ids in enumerate(tokens["input_ids"]):
        word_ids = tokens.word_ids(index)
        missing = set(range(len(inputs[index]))) - set(word_ids)
        if missing:
            # WordPiece can discard Unicode format or whitespace-only source tokens.
            # Keep their original position and label, supplying one UNK model token.
            fixed = [tokenizer.unk_token if offset in missing else text
                     for offset, text in enumerate(inputs[index])]
            repaired = tokenizer(fixed, is_split_into_words=True, add_special_tokens=False)
            ids = repaired["input_ids"]
            word_ids = repaired.word_ids()
            replacements += len(missing)
            if set(word_ids) != set(range(len(fixed))):
                raise ValueError("WordPiece could not preserve word indices even with UNK fallback")
        start = 0
        owned = set()
        while start < len(ids):
            stop = min(start + capacity, len(ids))
            first = [(pos - start + 1, word_ids[pos]) for pos in range(start, stop)
                     if pos == 0 or word_ids[pos] != word_ids[pos - 1]]
            labels = [(-100, -100)] * (stop - start + 2)
            if tag_layers is not None:
                for pos, word_index in first:
                    if word_index not in owned:
                        labels[pos] = tuple(tag_layers[index][layer][word_index] for layer in range(2))
                        owned.add(word_index)
            output.append(Window(index, [tokenizer.cls_token_id, *ids[start:stop], tokenizer.sep_token_id],
                                 first, labels))
            if stop == len(ids):
                break
            start += capacity - min(32, capacity // 2)
    if replacements:
        LOG.warning("Supplied UNK for %d source words discarded by WordPiece", replacements)
    return output


def batch(windows, pad_id, device):
    width = max(len(window.ids) for window in windows)
    ids = torch.full((len(windows), width), pad_id, dtype=torch.long)
    mask = torch.zeros_like(ids)
    labels = torch.full((len(windows), width, 2), -100, dtype=torch.long)
    for index, window in enumerate(windows):
        length = len(window.ids)
        ids[index, :length] = torch.tensor(window.ids)
        mask[index, :length] = 1
        labels[index, :length] = torch.tensor(window.labels)
    return ids.to(device), mask.to(device), labels.to(device)


@torch.inference_mode()
def infer(model, tokenizer, windows, lengths, batch_size=32):
    model.eval()
    device = next(model.parameters()).device
    results = defaultdict(dict)
    for start in range(0, len(windows), batch_size):
        group = windows[start:start + batch_size]
        ids, mask, _ = batch(group, tokenizer.pad_token_id, device)
        probabilities = model(ids, mask).softmax(-1).cpu()
        for window, sequence in zip(group, probabilities, strict=True):
            for position, word_index in window.first:
                center = min(position, len(window.ids) - position - 1)
                prior = results[window.item].get(word_index)
                if prior is None or center > prior[0]:
                    results[window.item][word_index] = (center, sequence[position])
    return [
        torch.stack([results[index][word_index][1] for word_index in range(length)])
        for index, length in enumerate(lengths)
    ]
