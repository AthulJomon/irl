"""Settings, read from the environment (or a .env file). Secrets have placeholders only."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "dev"
    database_url: str = "postgresql+psycopg://irl:irl@localhost:5432/irl"
    redis_url: str | None = "redis://localhost:6379/0"

    jwt_secret: str = "change-me"
    jwt_ttl_days: int = 30
    otp_pepper: str = "change-me-too"
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 5
    otp_max_sends: int = 3
    otp_send_window_seconds: int = 600

    google_client_ids: str = ""  # comma separated
    google_places_api_key: str = ""
    geocoder_timeout_seconds: float = 4.0

    admin_api_key: str = ""
    sms_provider: str = "console"

    # Bengaluru bounding box (lng/lat), used to keep venues and geocoder results in the city.
    city_min_lng: float = 77.30
    city_min_lat: float = 12.70
    city_max_lng: float = 77.90
    city_max_lat: float = 13.25
    city_centre_lng: float = 77.5946
    city_centre_lat: float = 12.9716

    # Ranking (open question Q6): equal weights to start, tuned in beta.
    rank_weight_time: float = 1.0
    rank_weight_distance: float = 1.0
    rank_weight_going: float = 1.0
    rank_weight_trust: float = 1.0
    rank_time_scale_hours: float = 6.0  # time factor halves this many hours before start
    rank_distance_scale_km: float = 5.0  # distance factor halves at this distance
    rank_going_reference: int = 200  # going count that earns the full going factor
    rank_floor: float = 0.05  # no factor goes below this, so small new events still rank

    # Lifecycle (Q9 and shared rules)
    drop_confirms_to_live: int = 2
    flags_to_hide: int = 3
    default_duration_hours: int = 4
    scout_points_per_live_drop: int = 1  # Q18

    # Abuse limits (spec "Not covered by the plan" proposal)
    max_drops_per_day: int = 10
    max_flags_per_day: int = 20

    # Drops
    drop_max_days_ahead: int = 60
    preview_timeout_seconds: float = 10.0
    venue_match_metres: float = 150.0

    events_cache_seconds: int = 60

    @property
    def google_client_id_list(self) -> list[str]:
        return [c.strip() for c in self.google_client_ids.split(",") if c.strip()]

    @property
    def rank_weights(self) -> dict[str, float]:
        return {
            "time": self.rank_weight_time,
            "distance": self.rank_weight_distance,
            "going": self.rank_weight_going,
            "trust": self.rank_weight_trust,
        }

    def in_city(self, lng: float, lat: float) -> bool:
        return self.city_min_lng <= lng <= self.city_max_lng and self.city_min_lat <= lat <= self.city_max_lat

    cors_origins: list[str] = Field(default_factory=list)


@lru_cache
def get_settings() -> Settings:
    return Settings()
