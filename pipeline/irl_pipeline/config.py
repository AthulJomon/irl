"""Pipeline settings, read from the environment (or a .env file).

Keys are placeholders only. Every threshold the spec calls a "starting value" is here, so the
Tester's evaluation set can tune them without a code change.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class PipelineSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Stage 3: extract. The model is NOT chosen yet (Q4): Athul picks after the bake-off.
    # extractor: "rules" (free, no key, weak baseline), "anthropic", "openai" or "gemini".
    extractor: str = "rules"
    extractor_model: str = ""  # e.g. claude-haiku-5-5; required for every extractor but "rules"
    # ocr: "none", "rapidocr" (free, local), "google_vision" (paid, key), or "model" (send the
    # poster image to the extractor model itself, which reads it).
    ocr: str = "none"
    extract_timeout_seconds: float = 30.0
    extract_min_confidence: float = 0.6  # below this the event stays pending for review
    max_images_per_post: int = 2

    anthropic_api_key: str = ""  # or an `ant auth login` profile; the SDK finds either
    openai_api_key: str = ""
    gemini_api_key: str = ""
    google_vision_api_key: str = ""

    # --- Stage 2: collect (official APIs only).
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_user_agent: str = "irl-events-bot/0.1 (by u/CHANGE_ME)"
    x_bearer_token: str = ""  # X is paid and "later" in the spec (Q7); off without a token
    instagram_graph_version: str = "v21.0"
    collect_every_minutes_partner: int = 30
    collect_every_minutes_other: int = 120
    collect_retries: int = 3
    collect_unhealthy_hours: int = 24
    http_timeout_seconds: float = 15.0

    # --- Stage 4: place and merge (starting values for the Tester to tune).
    merge_distance_metres: float = 150.0
    merge_start_minutes: int = 60
    merge_title_similarity: float = 0.85
    # embedder: "local" (free, hashed character n-grams), "openai" or "gemini". 768 numbers,
    # the size of events.title_embedding.
    embedder: str = "local"
    embedder_model: str = ""

    # --- Stage 5: trust and publish (Q9 default: publish at 0.7).
    publish_threshold: float = 0.7
    trust_mention_bonus: float = 0.1  # per extra distinct source
    trust_mention_bonus_max: float = 0.3
    trust_verified_bonus: float = 0.4
    trust_confirm_bonus: float = 0.1
    trust_confirm_bonus_max: float = 0.3
    trust_flag_penalty: float = 0.15
    trust_user_drop_base: float = 0.3  # a user drop's starting point (it goes live by B9's rule)

    # --- Feedback loop (P7): reputation nudges, kept inside [min, max].
    rep_going: float = 0.01
    rep_confirm: float = 0.02
    rep_flag_upheld: float = -0.10
    rep_accurate: float = 0.03
    rep_min: float = 0.05
    rep_max: float = 0.95
    feedback_lookback_days: int = 14

    # --- Jobs (P1)
    job_retries: int = 3

    # Let the API process use the pipeline's link reader for drop previews.
    pipeline_in_api: bool = True


@lru_cache
def get_pipeline_settings() -> PipelineSettings:
    return PipelineSettings()
