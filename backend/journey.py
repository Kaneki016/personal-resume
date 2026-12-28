"""Validated yearly journey overviews and learning/milestone entries with hybrid privacy."""
import json
import re
from datetime import date, datetime, timezone
from urllib.parse import urlsplit

if __package__:
    from . import content
else:
    import content

KINDS = ('learned', 'done', 'reflection')
KIND_LABELS = {'learned': 'Learned', 'done': 'Built & Done', 'reflection': 'Reflection'}
GOAL_STATUSES = ('planned', 'in_progress', 'achieved', 'partial', 'dropped')
GOAL_STATUS_LABELS = {
    'planned': 'Planned',
    'in_progress': 'In progress',
    'achieved': 'Achieved',
    'partial': 'Partially achieved',
    'dropped': 'Dropped / pivoted',
}


def _now_text():
    return datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')


def _text(value, name, limit, required=False):
    if not isinstance(value, str):
        raise ValueError(f'{name} must be text.')
    value = value.strip()
    if (required and not value) or len(value) > limit:
        raise ValueError(f'Check {name} (maximum {limit} characters).')
    if any(ord(ch) < 32 and ch not in '\n\r\t' for ch in value):
        raise ValueError(f'Invalid characters in {name}.')
    return value


def _int(value, low, high, name='value'):
    if isinstance(value, bool):
        raise ValueError(f'Invalid {name}.')
    try:
        parsed = int(value)
    except (ValueError, TypeError):
        raise ValueError(f'Invalid {name}.')
    if str(parsed) != str(value) or not low <= parsed <= high:
        raise ValueError(f'Check {name} ({low}–{high}).')
    return parsed


def _flag(value):
    if isinstance(value, bool):
        return int(value)
    return _int(value, 0, 1, 'visibility')


def _images(value, max_count, label):
    if value is None:
        return json.dumps([])
    if not isinstance(value, list) or len(value) > max_count:
        raise ValueError(f'Use up to {max_count} images for {label}.')
    cleaned = []
    for item in value:
        if not isinstance(item, str) or len(item) > 300 or not content.image_path(item):
            raise ValueError('Upload images or choose existing site images.')
        if item not in cleaned:
            cleaned.append(item)
    return json.dumps(cleaned)


def _link(value):
    link = _text(value or '', 'link', 1000, required=False)
    if not link:
        return ''
    parsed = urlsplit(link)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError('Use a full http or https URL for link.')
    return link


def _entry_date(value, year):
    raw = _text(value or '', 'entry date', 10, required=False)
    if not raw:
        return ''
    if re.fullmatch(r'\d{4}-\d{2}', raw):
        month = int(raw[5:7])
        if not 1 <= month <= 12:
            raise ValueError('Use a valid month (YYYY-MM).')
    elif re.fullmatch(r'\d{4}-\d{2}-\d{2}', raw):
        date.fromisoformat(raw)
    else:
        raise ValueError('Use YYYY-MM or YYYY-MM-DD for entry date.')
    if not raw.startswith(f'{year}-'):
        raise ValueError(f'Entry date must fall inside {year}.')
    return raw


def clean_year(year, data):
    if not isinstance(data, dict):
        raise ValueError('Check the year overview fields.')
    year_int = _int(year, 1990, 2100, 'year')
    return {
        'id': year_int,
        'theme': _text(data.get('theme', ''), 'theme', 160, required=False),
        'summary': _text(data.get('summary', ''), 'summary', 4000, required=False),
        'highlights': _text(data.get('highlights', ''), 'highlights', 2000, required=False),
        'photos': _images(data.get('photos', []), 12, 'a year overview'),
        'published': _flag(data.get('published', 0)),
        'updated_at': _now_text(),
    }


def clean_entry(data):
    if not isinstance(data, dict):
        raise ValueError('Check the journey entry fields.')
    year = _int(data.get('year'), 1990, 2100, 'year')
    kind = data.get('kind', '')
    if kind not in KINDS:
        raise ValueError('Choose Learned, Built & Done, or Reflection.')
    return {
        'year': year,
        'entry_date': _entry_date(data.get('entry_date', ''), year),
        'kind': kind,
        'title': _text(data.get('title', ''), 'title', 160, required=True),
        'summary': _text(data.get('summary', ''), 'summary', 700, required=True),
        'details': _text(data.get('details', ''), 'details', 6000, required=False),
        'tags': _text(data.get('tags', ''), 'tags', 300, required=False),
        'link': _link(data.get('link', '')),
        'images': _images(data.get('images', []), 8, 'an entry'),
        'published': _flag(data.get('published', 0)),
        'position': _int(data.get('position', 0), 0, 999, 'display order'),
        'updated_at': _now_text(),
    }


def clean_goal(data):
    if not isinstance(data, dict):
        raise ValueError('Check the year goal fields.')
    year = _int(data.get('year'), 1990, 2100, 'year')
    status = data.get('status', 'planned')
    if status not in GOAL_STATUSES:
        raise ValueError('Choose a valid goal status.')
    return {
        'year': year,
        'title': _text(data.get('title', ''), 'goal title', 160, required=True),
        'category': _text(data.get('category', ''), 'category', 60, required=False),
        'target': _text(data.get('target', ''), 'target', 1000, required=False),
        'status': status,
        'review': _text(data.get('review', ''), 'year-end review', 3000, required=False),
        'published': _flag(data.get('published', 0)),
        'position': _int(data.get('position', 0), 0, 999, 'display order'),
        'updated_at': _now_text(),
    }


def _parse_overview(row):
    return {
        'year': row['id'],
        'theme': row['theme'],
        'summary': row['summary'],
        'highlights': row['highlights'],
        'photos': json.loads(row['photos']),
        'published': row['published'],
        'updated_at': row['updated_at'],
    }


def _parse_entry(row):
    tags = [tag.strip() for tag in row['tags'].split(',') if tag.strip()]
    return {
        'id': row['id'],
        'year': row['year'],
        'entry_date': row['entry_date'],
        'kind': row['kind'],
        'title': row['title'],
        'summary': row['summary'],
        'details': row['details'],
        'tags': row['tags'],
        'tag_list': tags,
        'link': row['link'],
        'images': json.loads(row['images']),
        'published': row['published'],
        'position': row['position'],
        'updated_at': row['updated_at'],
    }


def _parse_goal(row):
    return {
        'id': row['id'],
        'year': row['year'],
        'title': row['title'],
        'category': row['category'],
        'target': row['target'],
        'status': row['status'],
        'review': row['review'],
        'published': row['published'],
        'position': row['position'],
        'updated_at': row['updated_at'],
    }


def list_journey(c, public=False):
    overviews = {}
    for row in c.execute('SELECT * FROM journey_years' + (' WHERE published=1' if public else '') + ' ORDER BY id DESC'):
        overviews[row['id']] = _parse_overview(row)

    entries_by_year = {}
    sql = 'SELECT * FROM journey_entries' + (' WHERE published=1' if public else '') + ' ORDER BY year DESC, entry_date DESC, position ASC, id DESC'
    for row in c.execute(sql):
        entry = _parse_entry(row)
        entries_by_year.setdefault(entry['year'], []).append(entry)

    goals_by_year = {}
    goal_sql = 'SELECT * FROM journey_goals' + (' WHERE published=1' if public else '') + ' ORDER BY year DESC, position ASC, id ASC'
    for row in c.execute(goal_sql):
        goal = _parse_goal(row)
        goals_by_year.setdefault(goal['year'], []).append(goal)

    all_years = sorted(set(overviews) | set(entries_by_year) | set(goals_by_year), reverse=True)
    years = []
    totals = {
        'years_count': 0,
        'learned_count': 0,
        'done_count': 0,
        'reflection_count': 0,
        'total_entries': 0,
        'goals_total': 0,
        'goals_achieved': 0,
    }
    if not public:
        totals['private_count'] = 0
        totals['goals_private'] = 0

    for year in all_years:
        overview = overviews.get(year)
        entries = entries_by_year.get(year, [])
        goals = goals_by_year.get(year, [])
        if public and not overview and not entries and not goals:
            continue
        counts = {
            'learned': sum(1 for e in entries if e['kind'] == 'learned'),
            'done': sum(1 for e in entries if e['kind'] == 'done'),
            'reflection': sum(1 for e in entries if e['kind'] == 'reflection'),
            'total': len(entries),
        }
        goal_summary = {
            'total': len(goals),
            'achieved': sum(1 for g in goals if g['status'] == 'achieved'),
            'partial': sum(1 for g in goals if g['status'] == 'partial'),
            'in_progress': sum(1 for g in goals if g['status'] == 'in_progress'),
            'planned': sum(1 for g in goals if g['status'] == 'planned'),
            'dropped': sum(1 for g in goals if g['status'] == 'dropped'),
            'reviewed': sum(1 for g in goals if g['review'].strip()),
        }
        if not public:
            counts['private'] = sum(1 for e in entries if not e['published'])
            goal_summary['private'] = sum(1 for g in goals if not g['published'])
            totals['private_count'] += counts['private']
            totals['goals_private'] += goal_summary['private']
        totals['years_count'] += 1
        totals['learned_count'] += counts['learned']
        totals['done_count'] += counts['done']
        totals['reflection_count'] += counts['reflection']
        totals['total_entries'] += counts['total']
        totals['goals_total'] += goal_summary['total']
        totals['goals_achieved'] += goal_summary['achieved']
        years.append({
            'year': year,
            'overview': overview,
            'entries': entries,
            'counts': counts,
            'goals': goals,
            'goal_summary': goal_summary,
        })

    return {'years': years, 'stats': totals}


def homepage_preview(c, max_years=3, max_entries=3):
    data = list_journey(c, public=True)
    preview_years = [
        {**year_item, 'entries': year_item['entries'][:max_entries]}
        for year_item in data['years'][:max_years]
    ]
    return {'years': preview_years, 'stats': data['stats']}


def public_image(c, path):
    for row in c.execute('SELECT photos FROM journey_years WHERE published=1'):
        if path in json.loads(row['photos']):
            return True
    for row in c.execute('SELECT images FROM journey_entries WHERE published=1'):
        if path in json.loads(row['images']):
            return True
    return False


def save_year(c, year, data, audit):
    record = clean_year(year, data)
    existing = c.execute('SELECT * FROM journey_years WHERE id=?', (record['id'],)).fetchone()
    before = dict(existing) if existing else None
    c.execute(
        'INSERT INTO journey_years(id,theme,summary,highlights,photos,published,updated_at) '
        'VALUES(?,?,?,?,?,?,?) '
        'ON CONFLICT(id) DO UPDATE SET theme=excluded.theme,summary=excluded.summary,'
        'highlights=excluded.highlights,photos=excluded.photos,published=excluded.published,updated_at=excluded.updated_at',
        (record['id'], record['theme'], record['summary'], record['highlights'],
         record['photos'], record['published'], record['updated_at']),
    )
    audit(c, 'update' if before else 'create', 'journey_years', record['id'], before, record)
    return _parse_overview(record)


def create_entry(c, data, audit):
    record = clean_entry(data)
    fields = list(record)
    entry_id = c.execute(
        f"INSERT INTO journey_entries ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)})",
        list(record.values()),
    ).lastrowid
    audit(c, 'create', 'journey_entries', entry_id, None, record)
    return {'id': entry_id}


def update_entry(c, entry_id, data, audit):
    existing = c.execute('SELECT * FROM journey_entries WHERE id=?', (entry_id,)).fetchone()
    if not existing:
        raise LookupError('Journey entry not found.')
    before = dict(existing)
    record = clean_entry(data)
    fields = list(record)
    c.execute(
        f"UPDATE journey_entries SET {','.join(k+'=?' for k in fields)} WHERE id=?",
        [*record.values(), entry_id],
    )
    audit(c, 'update', 'journey_entries', entry_id, before, record)
    return {'id': entry_id}


def delete_entry(c, entry_id, audit):
    existing = c.execute('SELECT * FROM journey_entries WHERE id=?', (entry_id,)).fetchone()
    if not existing:
        raise LookupError('Journey entry not found.')
    before = dict(existing)
    c.execute('DELETE FROM journey_entries WHERE id=?', (entry_id,))
    audit(c, 'delete', 'journey_entries', entry_id, before, None)
    return {'id': entry_id, 'deleted': True}


def create_goal(c, data, audit):
    record = clean_goal(data)
    fields = list(record)
    goal_id = c.execute(
        f"INSERT INTO journey_goals ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)})",
        list(record.values()),
    ).lastrowid
    audit(c, 'create', 'journey_goals', goal_id, None, record)
    return {'id': goal_id}


def update_goal(c, goal_id, data, audit):
    existing = c.execute('SELECT * FROM journey_goals WHERE id=?', (goal_id,)).fetchone()
    if not existing:
        raise LookupError('Year goal not found.')
    before = dict(existing)
    record = clean_goal(data)
    fields = list(record)
    c.execute(
        f"UPDATE journey_goals SET {','.join(k+'=?' for k in fields)} WHERE id=?",
        [*record.values(), goal_id],
    )
    audit(c, 'update', 'journey_goals', goal_id, before, record)
    return {'id': goal_id}


def delete_goal(c, goal_id, audit):
    existing = c.execute('SELECT * FROM journey_goals WHERE id=?', (goal_id,)).fetchone()
    if not existing:
        raise LookupError('Year goal not found.')
    before = dict(existing)
    c.execute('DELETE FROM journey_goals WHERE id=?', (goal_id,))
    audit(c, 'delete', 'journey_goals', goal_id, before, None)
    return {'id': goal_id, 'deleted': True}
