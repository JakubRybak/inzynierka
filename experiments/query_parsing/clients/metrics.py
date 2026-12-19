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


def stage_metrics(call):
    return {"latency_seconds": call.latency_seconds, "cost_usd": call.cost_usd,
            **(getattr(call, "metrics", None) or {})}


def cost_before_cache(stages):
    return sum(stage.get("cost", {}).get("total_without_cache_discount_usd", stage["cost_usd"])
               for stage in stages)


def jev_metrics(raw, elapsed, cost):
    tokens = raw["input_tokens"]
    output = raw.get("output_tokens")
    usage = {"input_tokens": tokens, "output_tokens": output,
             "reasoning_tokens": None, "cached_tokens": None,
             "total_tokens": tokens + output if output is not None else None}
    return metrics(usage, elapsed, cost, 0.0, cost)


def cerebras_metrics(raw, elapsed, input_rate, output_rate):
    tokens = raw.get("prompt_tokens", 0)
    completion = raw.get("completion_tokens", 0)
    reasoning = (raw.get("completion_tokens_details") or {}).get("reasoning_tokens")
    cached = (raw.get("prompt_tokens_details") or {}).get("cached_tokens")
    # Cerebras includes reasoning in completion tokens and bills cached input at full price.
    usage = {"input_tokens": raw.get("prompt_tokens"),
             "output_tokens": completion - (reasoning or 0) if "completion_tokens" in raw else None,
             "reasoning_tokens": reasoning, "cached_tokens": cached,
             "total_tokens": raw.get("total_tokens", tokens + completion)}
    return metrics(usage, elapsed, tokens * input_rate, completion * output_rate,
                   tokens * input_rate, raw.get("time_info"))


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
