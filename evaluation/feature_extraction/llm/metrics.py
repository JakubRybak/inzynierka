"""Per-call token counts, provider timings and estimated costs in USD."""


def metrics(usage, elapsed, input_usd, output_usd, uncached_usd, times=None):
    times = times or {}
    return {
        "usage": usage,
        "timing": {
            "latency_seconds": elapsed,
            "queue_seconds": times.get("queue_time"),
            "prompt_seconds": times.get("prompt_time"),
            "generation_seconds": times.get("completion_time"),
            "server_total_seconds": times.get("total_time"),
        },
        "cost": {
            "input_usd": input_usd,
            "output_usd": output_usd,
            "total_usd": input_usd + output_usd,
            "total_without_cache_discount_usd": uncached_usd + output_usd,
        },
    }


def vertex_metrics(raw, elapsed, input_rate, output_rate):
    # Both Gemini variants charge 10% of the applicable input rate for cache hits.
    tokens = raw["promptTokenCount"]
    cached = raw.get("cachedContentTokenCount")
    output = raw.get("candidatesTokenCount", 0)
    reasoning = raw.get("thoughtsTokenCount")
    details = {part["modality"]: part["tokenCount"] for part in raw.get("promptTokensDetails", [])}
    usage = {
        "input_tokens": tokens,
        "input_text_tokens": details.get("TEXT"),
        "input_image_tokens": details.get("IMAGE"),
        "output_tokens": raw.get("candidatesTokenCount"),
        "reasoning_tokens": reasoning,
        "cached_tokens": cached,
        "total_tokens": raw.get("totalTokenCount", tokens + output + (reasoning or 0)),
    }
    billed = tokens - 0.9 * (cached or 0)
    return metrics(usage, elapsed, billed * input_rate,
                   (output + (reasoning or 0)) * output_rate, tokens * input_rate)


def call_metrics(raw, config, elapsed=None):
    return vertex_metrics(raw, elapsed, config['input_usd_per_million'] / 1_000_000,
                          config['output_usd_per_million'] / 1_000_000)
