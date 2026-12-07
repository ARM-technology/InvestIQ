import json
import os
from typing import Any
import requests

CREATE_TWEET_URL = "https://x.com/i/api/graphql/l4hk8uVGvR-a8kzQ4nOhPA/CreateTweet"
QUERY_ID = "l4hk8uVGvR-a8kzQ4nOhPA"
MAX_TEXT_LENGTH = 120

DEFAULT_BEARER = (
    "Bearer AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs"
    "%3D1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA"
)

DEFAULT_FEATURES: dict[str, bool] = {
    "premium_content_api_read_enabled": False,
    "communities_web_enable_tweet_community_results_fetch": True,
    "c9s_tweet_anatomy_moderator_badge_enabled": True,
    "responsive_web_grok_analyze_button_fetch_trends_enabled": False,
    "responsive_web_grok_analyze_post_followups_enabled": True,
    "rweb_cashtags_composer_attachment_enabled": True,
    "responsive_web_jetfuel_frame": True,
    "rweb_sports_post_context_enabled": True,
    "x_elections_post_context_enabled": True,
    "responsive_web_grok_share_attachment_enabled": True,
    "responsive_web_grok_annotations_enabled": True,
    "responsive_web_edit_tweet_api_enabled": True,
    "rweb_conversational_replies_downvote_enabled": False,
    "graphql_is_translatable_rweb_tweet_is_translatable_enabled": True,
    "view_counts_everywhere_api_enabled": True,
    "longform_notetweets_consumption_enabled": True,
    "responsive_web_twitter_article_tweet_consumption_enabled": True,
    "content_disclosure_indicator_enabled": True,
    "content_disclosure_ai_generated_indicator_enabled": True,
    "responsive_web_grok_show_grok_translated_post": True,
    "responsive_web_grok_analysis_button_from_backend": True,
    "post_ctas_fetch_enabled": True,
    "longform_notetweets_rich_text_read_enabled": True,
    "longform_notetweets_inline_media_enabled": False,
    "profile_label_improvements_pcf_label_in_post_enabled": True,
    "responsive_web_profile_redirect_enabled": True,
    "rweb_tipjar_consumption_enabled": False,
    "verified_phone_label_enabled": False,
    "responsive_web_nested_quote_preview_enabled": True,
    "articles_preview_enabled": True,
    "rweb_cashtags_enabled": True,
    "responsive_web_grok_community_note_auto_translation_is_enabled": True,
    "freedom_of_speech_not_reach_fetch_enabled": True,
    "standardized_nudges_misinfo": True,
    "tweet_with_visibility_results_prefer_gql_limited_actions_policy_enabled": True,
    "responsive_web_grok_image_annotation_enabled": True,
    "responsive_web_grok_imagine_annotation_enabled": True,
    "responsive_web_made_on_x_label_enabled": False,
    "responsive_web_graphql_timeline_navigation_enabled": True,
}


def send_post(
    user_id: str,
    token: str,
    ct0: str,
    text: str,
    *,
    bearer_token: str = DEFAULT_BEARER,
    transaction_id: str | None = None,
    timeout: float = 20.0,
) -> dict[str, Any]:
    """
    يرسل منشوراً عبر GraphQL CreateTweet.
    الباراميترات الإجبارية الأربعة:
      - user_id: معرف المستخدم
      - token: قيمة auth_token
      - ct0: قيمة CSRF token (ct0)
      - text: نص المنشور (بحد أقصى 120 حرفاً، المسافات والأسطر الجديدة محسوبة)
    """
    for name, val in (("user_id", user_id), ("token", token), ("ct0", ct0), ("text", text)):
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"الباراميتر '{name}' إجباري ولا يمكن أن يكون فارغاً.")

    # في بايثون، المسافات والأسطر الجديدة (\n) تُحسب كحرف واحد لكل منها في len(text)
    if len(text) > MAX_TEXT_LENGTH:
        raise ValueError(
            f"طول النص ({len(text)}) يتجاوز الحد الأقصى المسموح ({MAX_TEXT_LENGTH} حرفاً)."
        )

    tx_id = transaction_id or os.getenv("X_CLIENT_TRANSACTION_ID", "")

    cookies = {
        "auth_token": token,
        "ct0": ct0,
        "twid": f"u={user_id}",
    }

    headers = {
        "accept": "*/*",
        "accept-language": "en-US,en;q=0.5",
        "authorization": bearer_token if bearer_token.startswith("Bearer ") else f"Bearer {bearer_token}",
        "content-type": "application/json",
        "origin": "https://x.com",
        "referer": "https://x.com/home",
        "user-agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
        ),
        "x-csrf-token": ct0,
        "x-twitter-active-user": "yes",
        "x-twitter-auth-type": "OAuth2Session",
        "x-twitter-client-language": "en",
    }
    if tx_id:
        headers["x-client-transaction-id"] = tx_id

    payload = {
        "variables": {
            "tweet_text": text,
            "media": {
                "media_entities": [],
                "possibly_sensitive": False,
            },
            "semantic_annotation_ids": [],
            "disallowed_reply_options": None,
            "semantic_annotation_options": {
                "source": "UniversalLink",
            },
        },
        "features": DEFAULT_FEATURES,
        "queryId": QUERY_ID,
    }

    response = requests.post(
        CREATE_TWEET_URL,
        headers=headers,
        cookies=cookies,
        data=json.dumps(payload, ensure_ascii=False),
        timeout=timeout,
    )
    response.raise_for_status()
    data = response.json()

    if "errors" in data and data["errors"]:
        raise RuntimeError(f"فشل الإرسال من X: {json.dumps(data['errors'], ensure_ascii=False)}")

    return data