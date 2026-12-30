'''
Function:
    Search Result Ranking and Cross-Source Grouping Utilities
Author:
    Zhenchao Jin
WeChat Official Account (微信公众号):
    Charles的皮卡丘
'''
from __future__ import annotations
import re
import unicodedata
from typing import Any, Dict, Iterable, List, Optional, Tuple
from .data import SongInfo


LOSSLESS_QUALITY_EXTS = {'flac', 'wav', 'alac', 'ape', 'wv', 'tta', 'dsf', 'dff'}
VERSION_PENALTY_KEYWORDS = (
    '伴奏', 'instrumental', 'karaoke', 'ktv', 'live', '现场',
    'dj', 'remix', '翻唱', 'cover', '铃声', 'ringtone', '片段', 'demo', 'acapella',
)
DEFAULT_SOURCE_WEIGHTS: Dict[str, float] = {
    'NeteaseMusicClient': 1.0,
    'QQMusicClient': 1.0,
    'KugouMusicClient': 0.95,
    'KuwoMusicClient': 0.95,
    'MiguMusicClient': 0.95,
    'QianqianMusicClient': 0.90,
    'BodianMusicClient': 0.88,
    'AppleMusicClient': 0.98,
    'SpotifyMusicClient': 0.96,
    'TidalMusicClient': 0.98,
    'QobuzMusicClient': 0.98,
    'YouTubeMusicClient': 0.90,
    'SoundCloudMusicClient': 0.85,
}
_SUFFIX_PAREN_RE = re.compile(r'[\(\[（【][^)\]）】]{1,40}[\)\]）】]\s*$')
_SUFFIX_DASH_RE = re.compile(r'\s*[-–—]\s*(?:live|dj|remix|伴奏|纯音乐|翻唱|cover|现场版?|铃声).*$', re.IGNORECASE)
_PUNCT_RE = re.compile(r'[^\w\u4e00-\u9fff]+')


def normalizetext(text: Optional[str]) -> str:
    '''Normalize text for fuzzy/exact matching across width, case, and punctuation.'''
    if not text:
        return ''
    s = unicodedata.normalize('NFKC', str(text)).lower().strip()
    s = _PUNCT_RE.sub(' ', s)
    return ' '.join(s.split())


def stripversionsuffix(text: Optional[str]) -> str:
    '''Strip common trailing version tags like (Live), (DJ版), (伴奏).'''
    if not text:
        return ''
    s = unicodedata.normalize('NFKC', str(text)).strip()
    while True:
        new_s = _SUFFIX_PAREN_RE.sub('', s).strip()
        if new_s == s:
            break
        s = new_s
    s = _SUFFIX_DASH_RE.sub('', s).strip()
    return s


def parsefilesizebytes(song_info: SongInfo) -> int:
    '''Extract file size in bytes from SongInfo.'''
    raw_bytes = getattr(song_info, 'file_size_bytes', None)
    if isinstance(raw_bytes, (int, float)) and raw_bytes > 0:
        return int(raw_bytes)
    fs = str(getattr(song_info, 'file_size', '') or '').strip().upper()
    if not fs or fs in {'-', 'NULL', 'NONE', 'N/A'}:
        return 0
    m = re.match(r'^([0-9]+(?:\.[0-9]+)?)\s*(GB|MB|KB|B)?', fs)
    if not m:
        return 0
    val = float(m.group(1))
    unit = m.group(2) or 'MB'
    scale = {'B': 1, 'KB': 1024, 'MB': 1024 ** 2, 'GB': 1024 ** 3}.get(unit, 1024 ** 2)
    return int(val * scale)


def parsedurations(song_info: SongInfo) -> int:
    '''Extract duration in seconds from SongInfo.'''
    raw_dur = getattr(song_info, 'duration_s', None)
    if isinstance(raw_dur, (int, float)) and raw_dur > 0:
        return int(raw_dur)
    dur = str(getattr(song_info, 'duration', '') or '').strip()
    if not dur or ':' not in dur:
        return 0
    parts = dur.split(':')
    try:
        nums = [int(float(p)) for p in parts]
    except ValueError:
        return 0
    if len(nums) == 2:
        return nums[0] * 60 + nums[1]
    if len(nums) == 3:
        return nums[0] * 3600 + nums[1] * 60 + nums[2]
    return 0


def _qualitykey(song_info: SongInfo) -> Tuple[int, int, int]:
    ext = str(getattr(song_info, 'ext', '') or '').lower().lstrip('.')
    is_lossless = 1 if ext in LOSSLESS_QUALITY_EXTS else 0
    bitrate = int(getattr(song_info, 'bitrate', 0) or 0)
    size_bytes = parsefilesizebytes(song_info)
    return (is_lossless, bitrate, size_bytes)


def scoresong(
    song_info: SongInfo,
    keyword: str = '',
    rank_idx: int = 0,
    source_weights: Optional[Dict[str, float]] = None,
) -> float:
    '''Compute a multi-dimensional relevance + quality + rank score for a SongInfo.'''
    score = 0.0
    kw_norm = normalizetext(keyword)
    raw_title = str(getattr(song_info, 'song_name', '') or '')
    title_norm = normalizetext(raw_title)
    core_title_norm = normalizetext(stripversionsuffix(raw_title))
    singers_norm = normalizetext(getattr(song_info, 'singers', ''))

    # 1. Keyword relevance (0 ~ 65)
    if kw_norm:
        if title_norm == kw_norm or core_title_norm == kw_norm:
            score += 40.0
        elif title_norm and (title_norm.startswith(kw_norm) or kw_norm.startswith(title_norm)):
            score += 28.0
        elif title_norm and (kw_norm in title_norm or title_norm in kw_norm):
            score += 22.0

        tokens = [t for t in kw_norm.split() if t]
        if tokens:
            title_hits = sum(1 for t in tokens if t in title_norm)
            singer_hits = sum(1 for t in tokens if t in singers_norm)
            score += min(title_hits, 3) * 8.0 + min(singer_hits, 3) * 7.0
            if len(tokens) >= 2 and title_hits > 0 and singer_hits > 0:
                score += 10.0
        elif singers_norm and kw_norm in singers_norm:
            score += 15.0

        # Penalize derivative versions unless explicitly requested in keyword
        title_lower = unicodedata.normalize('NFKC', raw_title).lower()
        kw_lower = unicodedata.normalize('NFKC', keyword).lower()
        if any(tag in title_lower and tag not in kw_lower for tag in VERSION_PENALTY_KEYWORDS):
            score -= 14.0

    # Short clip penalty
    dur_s = parsedurations(song_info)
    if 0 < dur_s < 30:
        score -= 18.0

    # 2. Platform API rank reciprocal (0 ~ 12)
    score += 12.0 / (max(0, rank_idx) + 1)

    # 3. Audio quality & file size (0 ~ 18)
    is_lossless, bitrate, size_bytes = _qualitykey(song_info)
    if is_lossless:
        score += 12.0
    elif bitrate >= 320:
        score += 7.0
    elif bitrate >= 192:
        score += 4.0
    elif bitrate > 0:
        score += 2.0
    elif size_bytes >= 20 * 1024 * 1024:
        score += 10.0
    elif size_bytes >= 8 * 1024 * 1024:
        score += 6.0
    elif size_bytes >= 3 * 1024 * 1024:
        score += 3.0

    score += min(size_bytes / (100 * 1024 * 1024), 1.0) * 3.0
    score += min(bitrate / 2000.0, 1.0) * 2.0

    # 4. Source priority weight (0 ~ 5)
    weights = source_weights if source_weights is not None else DEFAULT_SOURCE_WEIGHTS
    src = str(getattr(song_info, 'source', '') or '')
    score += float(weights.get(src, 0.85)) * 5.0

    return round(score, 4)


def _versiontag(raw_title: str) -> str:
    title_lower = unicodedata.normalize('NFKC', raw_title).lower()
    if any(k in title_lower for k in ('伴奏', 'instrumental', 'karaoke', 'ktv', 'acapella')):
        return 'instrumental'
    if any(k in title_lower for k in ('live', '现场')):
        return 'live'
    if any(k in title_lower for k in ('dj', 'remix')):
        return 'remix'
    if any(k in title_lower for k in ('翻唱', 'cover')):
        return 'cover'
    return ''


def _groupkey(song_info: SongInfo) -> Optional[Tuple[str, str, int, str]]:
    raw_title = str(getattr(song_info, 'song_name', '') or '')
    core_title = normalizetext(stripversionsuffix(raw_title))
    if not core_title:
        return None
    singers = normalizetext(getattr(song_info, 'singers', ''))
    primary_singer = singers.split()[0] if singers else ''
    dur_s = parsedurations(song_info)
    dur_bucket = round(dur_s / 6) if dur_s > 0 else 0
    return (core_title, primary_singer, dur_bucket, _versiontag(raw_title))


def songgroupkey(song_info: SongInfo) -> str:
    '''Return a stable string grouping key for cross-source duplicate detection.'''
    gk = _groupkey(song_info)
    return '|'.join(map(str, gk)) if gk is not None else ''


def groupandsortsongs(
    search_results: Dict[str, List[SongInfo]],
    keyword: str = '',
    sort_by: str = 'smart',
    group_duplicates: bool = True,
    source_weights: Optional[Dict[str, float]] = None,
) -> List[Tuple[SongInfo, bool]]:
    '''
    Sort and optionally group cross-source duplicate songs.
    Returns a list of (SongInfo, is_folded_duplicate) tuples.
    '''
    sort_by = (sort_by or 'smart').lower()
    if sort_by not in {'smart', 'quality', 'source', 'none'}:
        sort_by = 'smart'

    entries: List[Dict[str, Any]] = []
    for src_idx, (_, per_results) in enumerate(search_results.items()):
        for rank_idx, song_info in enumerate(per_results or []):
            entries.append({
                'song': song_info,
                'src_idx': src_idx,
                'rank_idx': rank_idx,
                'score': scoresong(song_info, keyword=keyword, rank_idx=rank_idx, source_weights=source_weights),
                'quality': _qualitykey(song_info),
            })

    if sort_by == 'none':
        return [(e['song'], False) for e in entries]

    if sort_by == 'smart':
        entries.sort(key=lambda e: (-e['score'], -e['quality'][0], -e['quality'][1], -e['quality'][2], e['src_idx'], e['rank_idx']))
    elif sort_by == 'quality':
        entries.sort(key=lambda e: (-e['quality'][0], -e['quality'][1], -e['quality'][2], -e['score'], e['src_idx'], e['rank_idx']))
    elif sort_by == 'source':
        entries.sort(key=lambda e: (e['src_idx'], e['rank_idx']))

    if not group_duplicates:
        return [(e['song'], False) for e in entries]

    # Cluster duplicates immediately after their highest-ranked primary item
    ordered_groups: List[List[SongInfo]] = []
    key_to_group_idx: Dict[Tuple[str, str, int], int] = {}
    for e in entries:
        song = e['song']
        gkey = _groupkey(song)
        if gkey is not None and gkey in key_to_group_idx:
            ordered_groups[key_to_group_idx[gkey]].append(song)
        else:
            if gkey is not None:
                key_to_group_idx[gkey] = len(ordered_groups)
            ordered_groups.append([song])

    result: List[Tuple[SongInfo, bool]] = []
    for grp in ordered_groups:
        result.append((grp[0], False))
        for dup in grp[1:]:
            result.append((dup, True))
    return result
