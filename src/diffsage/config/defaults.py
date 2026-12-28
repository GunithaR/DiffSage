from diffsage.config.schema import (
    AIConfig,
    DiffSageConfig,
    LoggingConfig,
    NetworkConfig,
    PartialAIConfig,
    PartialDiffSageConfig,
    PartialNetworkConfig,
)

DEFAULT_CONFIG = DiffSageConfig(
    ai=AIConfig(
        provider="gemini",
        model="gemini-3.5-flash-lite",
        credential_profile="default",
        max_output_tokens=1000,
        max_diff_characters=100_000,
    ),
    network=NetworkConfig(
        timeout=30,
        max_retries=3,
    ),
    logging=LoggingConfig(
        level="INFO",
    ),
)

# Defaults that differ for a provider; any setting from a file, variable or flag still wins.
# A model on your own computer loads for its first reply and then works slowly, and may
# spend part of its output on reasoning. 30,000 characters of diff are about 11,000
# tokens: 25 seconds of reading for a 12B model on a laptop, and within a 16k context.
PROVIDER_DEFAULTS: dict[str, PartialDiffSageConfig] = {
    "openai-compatible": PartialDiffSageConfig(
        ai=PartialAIConfig(max_output_tokens=4000, max_diff_characters=30_000),
        network=PartialNetworkConfig(timeout=180),
    ),
}
