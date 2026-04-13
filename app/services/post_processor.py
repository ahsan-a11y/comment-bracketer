import logging
from app.models.schemas import ExtractedComment

logger = logging.getLogger(__name__)

VALID_TOPICS = {
    "Aesthetics",
    "Agriculture and Forestry Resources",
    "Air Quality",
    "Biological Resources",
    "Cultural Resources",
    "Energy",
    "Geology and Soils",
    "Greenhouse Gas Emissions",
    "Hazards and Hazardous Materials",
    "Hydrology and Water Quality",
    "Land Use and Planning",
    "Mineral Resources",
    "Noise",
    "Population and Housing",
    "Public Services",
    "Recreation",
    "Transportation",
    "Tribal Cultural Resources",
    "Utilities and Service Systems",
    "Wildfire",
    "General/Administrative",
    "Project Description",
    "Alternatives",
    "Cumulative Impacts",
    "Environmental Justice",
    "Multiple Topics",
}


def assign_stable_ids(
    comments: list[ExtractedComment], agency_abbrev: str
) -> list[ExtractedComment]:
    for i, comment in enumerate(comments, 1):
        comment.comment_id = f"{agency_abbrev}-{i}"
        comment.comment_number = i
    return comments


def validate_topics(comments: list[ExtractedComment]) -> list[ExtractedComment]:
    for comment in comments:
        if comment.topic_guess not in VALID_TOPICS:
            best = _fuzzy_match_topic(comment.topic_guess)
            if best:
                logger.info(
                    f"Corrected topic '{comment.topic_guess}' → '{best}' for {comment.comment_id}"
                )
                comment.topic_guess = best
            else:
                logger.warning(
                    f"Unknown topic '{comment.topic_guess}' for {comment.comment_id}, defaulting to General/Administrative"
                )
                comment.topic_guess = "General/Administrative"
    return comments


def _fuzzy_match_topic(guess: str) -> str | None:
    guess_lower = guess.lower()
    for topic in VALID_TOPICS:
        if topic.lower() in guess_lower or guess_lower in topic.lower():
            return topic
    keyword_map = {
        "water": "Hydrology and Water Quality",
        "hydrology": "Hydrology and Water Quality",
        "storm": "Hydrology and Water Quality",
        "drainage": "Hydrology and Water Quality",
        "flood": "Hydrology and Water Quality",
        "sewer": "Utilities and Service Systems",
        "traffic": "Transportation",
        "vehicle": "Transportation",
        "road": "Transportation",
        "fish": "Biological Resources",
        "wildlife": "Biological Resources",
        "species": "Biological Resources",
        "habitat": "Biological Resources",
        "vegetation": "Biological Resources",
        "tree": "Biological Resources",
        "bird": "Biological Resources",
        "tribal": "Tribal Cultural Resources",
        "native american": "Tribal Cultural Resources",
        "indigenous": "Tribal Cultural Resources",
        "archaeological": "Cultural Resources",
        "historic": "Cultural Resources",
        "cultural": "Cultural Resources",
        "housing": "Population and Housing",
        "affordable": "Population and Housing",
        "displacement": "Population and Housing",
        "air": "Air Quality",
        "emission": "Air Quality",
        "noise": "Noise",
        "hazard": "Hazards and Hazardous Materials",
        "contamina": "Hazards and Hazardous Materials",
        "toxic": "Hazards and Hazardous Materials",
        "seismic": "Geology and Soils",
        "earthquake": "Geology and Soils",
        "geologic": "Geology and Soils",
        "school": "Public Services",
        "fire": "Public Services",
        "police": "Public Services",
        "park": "Recreation",
        "recreation": "Recreation",
        "land use": "Land Use and Planning",
        "zoning": "Land Use and Planning",
        "general plan": "Land Use and Planning",
        "permit": "General/Administrative",
        "fee": "General/Administrative",
        "filing": "General/Administrative",
        "procedur": "General/Administrative",
        "process": "General/Administrative",
        "justice": "Environmental Justice",
        "equity": "Environmental Justice",
        "energy": "Energy",
        "greenhouse": "Greenhouse Gas Emissions",
        "climate": "Greenhouse Gas Emissions",
        "wildfire": "Wildfire",
        "aesthetic": "Aesthetics",
        "visual": "Aesthetics",
        "scenic": "Aesthetics",
        "agriculture": "Agriculture and Forestry Resources",
        "farm": "Agriculture and Forestry Resources",
        "mineral": "Mineral Resources",
        "utility": "Utilities and Service Systems",
        "infrastructure": "Utilities and Service Systems",
        "cumulative": "Cumulative Impacts",
        "alternative": "Alternatives",
        "project description": "Project Description",
    }
    for keyword, topic in keyword_map.items():
        if keyword in guess_lower:
            return topic
    return None


ATTACHMENT_LABELS = {
    "tribal monitoring",
    "unanticipated discoveries",
    "environmental data",
    "filing fees",
    "conclusion",
}

PREAMBLE_LABELS = {
    "project description summary",
    "project description",
    "project summary",
    "cdfw role",
    "agency role",
    "agency authority",
    "introduction",
}


def filter_preamble_comments(comments: list[ExtractedComment]) -> list[ExtractedComment]:
    """Remove comments that are actually preamble/introductory sections.

    Agency letters often begin with a project description summary and agency role
    section before the actual comments. These are context-setting, not issues
    requiring a response.
    """
    if len(comments) <= 1:
        return comments

    filtered = []
    for comment in comments:
        label = (comment.section_label or "").strip().lower()
        if label in PREAMBLE_LABELS:
            logger.info(f"Filtered preamble comment: '{comment.section_label}' ({comment.comment_id})")
            continue
        filtered.append(comment)

    return filtered


def merge_split_attachments(comments: list[ExtractedComment]) -> list[ExtractedComment]:
    """Merge comments that were incorrectly split from the same attachment/section.

    Mitigation measure documents (Tribal Monitoring, Unanticipated Discoveries, etc.)
    should be a single comment even if they span multiple pages. If the LLM splits them,
    merge them back together.
    """
    if len(comments) <= 1:
        return comments

    merged: list[ExtractedComment] = []
    skip: set[int] = set()

    for i, comment in enumerate(comments):
        if i in skip:
            continue

        label = (comment.section_label or "").strip().lower()
        if label not in ATTACHMENT_LABELS:
            merged.append(comment)
            continue

        group_text_parts = [comment.text]
        group_summaries = [comment.comment_summary]
        for j in range(i + 1, len(comments)):
            if j in skip:
                continue
            other_label = (comments[j].section_label or "").strip().lower()
            if other_label == label and comments[j].commenter == comment.commenter:
                group_text_parts.append(comments[j].text)
                group_summaries.append(comments[j].comment_summary)
                skip.add(j)

        if len(group_text_parts) > 1:
            logger.info(
                f"Merged {len(group_text_parts)} split parts of '{comment.section_label}' "
                f"into one comment"
            )
            comment.text = "\n\n".join(group_text_parts)
            comment.comment_summary = group_summaries[0]

        merged.append(comment)

    return merged


def deduplicate(comments: list[ExtractedComment]) -> list[ExtractedComment]:
    """Remove near-duplicate comments based on text similarity."""
    if len(comments) <= 1:
        return comments

    unique = [comments[0]]
    for comment in comments[1:]:
        is_dup = False
        comment_words = set(comment.text.lower().split())
        for existing in unique:
            existing_words = set(existing.text.lower().split())
            if not comment_words or not existing_words:
                continue
            intersection = comment_words & existing_words
            smaller = min(len(comment_words), len(existing_words))
            if smaller > 0 and len(intersection) / smaller > 0.85:
                is_dup = True
                logger.info(f"Dedup: dropping near-duplicate of {existing.comment_id}")
                break
        if not is_dup:
            unique.append(comment)

    return unique


def validate_coverage(original_text: str, comments: list[ExtractedComment]) -> float:
    """Estimate what fraction of the original text is captured by extracted comments."""
    if not original_text.strip():
        return 1.0

    original_words = set(original_text.lower().split())
    covered_words = set()
    for c in comments:
        covered_words.update(c.text.lower().split())

    if not original_words:
        return 1.0

    coverage = len(original_words & covered_words) / len(original_words)
    if coverage < 0.5:
        logger.warning(f"Low text coverage: {coverage:.1%}")
    return coverage
