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


def _today_my():
    from datetime import timedelta
    return datetime.now(timezone(timedelta(hours=8))).date().isoformat()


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


def clean_goal(data, existing_progress=0):
    if not isinstance(data, dict):
        raise ValueError('Check the year goal fields.')
    year = _int(data.get('year'), 1990, 2100, 'year')
    status = data.get('status', 'planned')
    if status not in GOAL_STATUSES:
        raise ValueError('Choose a valid goal status.')
    raw_progress = data.get('progress')
    if raw_progress is None or raw_progress == '':
        progress = 100 if status == 'achieved' else existing_progress
    else:
        progress = _int(raw_progress, 0, 100, 'progress')
    return {
        'year': year,
        'title': _text(data.get('title', ''), 'goal title', 160, required=True),
        'category': _text(data.get('category', ''), 'category', 60, required=False),
        'target': _text(data.get('target', ''), 'target', 1000, required=False),
        'status': status,
        'progress': progress,
        'review': _text(data.get('review', ''), 'year-end review', 3000, required=False),
        'published': _flag(data.get('published', 0)),
        'position': _int(data.get('position', 0), 0, 999, 'display order'),
        'updated_at': _now_text(),
    }


def clean_goal_update(data, current_status):
    if not isinstance(data, dict):
        raise ValueError('Check the progress update fields.')
    raw_date = _text(data.get('recorded_date') or _today_my(), 'date', 10, required=True)
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', raw_date):
        raise ValueError('Use YYYY-MM-DD for update date.')
    parsed_date = date.fromisoformat(raw_date)
    if not 1990 <= parsed_date.year <= 2100:
        raise ValueError('Update date must be between 1990 and 2100.')
    progress = _int(data.get('progress'), 0, 100, 'progress')
    learned = _text(data.get('learned', ''), 'what you learned', 2000, required=True)
    raw_status = data.get('status')
    if raw_status is None or raw_status == '':
        if progress == 100:
            next_status = 'achieved'
        elif progress > 0 and current_status == 'planned':
            next_status = 'in_progress'
        else:
            next_status = current_status
    elif raw_status in GOAL_STATUSES:
        next_status = raw_status
    else:
        raise ValueError('Choose a valid goal status.')
    log_to_journey = _flag(data.get('log_to_journey', 0))
    return {
        'recorded_date': raw_date,
        'progress': progress,
        'learned': learned,
        'status': next_status,
        'log_to_journey': log_to_journey,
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


def _parse_goal(row, public=False, updates=None):
    item = {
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
    if not public:
        item['progress'] = row['progress']
        item['updates'] = updates if updates is not None else []
    return item


def list_journey(c, public=False):
    overviews = {}
    for row in c.execute('SELECT * FROM journey_years' + (' WHERE published=1' if public else '') + ' ORDER BY id DESC'):
        overviews[row['id']] = _parse_overview(row)

    entries_by_year = {}
    sql = 'SELECT * FROM journey_entries' + (' WHERE published=1' if public else '') + ' ORDER BY year DESC, entry_date DESC, position ASC, id DESC'
    for row in c.execute(sql):
        entry = _parse_entry(row)
        entries_by_year.setdefault(entry['year'], []).append(entry)

    updates_by_goal = {}
    if not public:
        for row in c.execute('SELECT id, goal_id, recorded_date, progress, learned, created_at FROM journey_goal_updates ORDER BY recorded_date DESC, id DESC'):
            updates_by_goal.setdefault(row['goal_id'], []).append({
                'id': row['id'],
                'goal_id': row['goal_id'],
                'recorded_date': row['recorded_date'],
                'progress': row['progress'],
                'learned': row['learned'],
                'created_at': row['created_at'],
            })

    goals_by_year = {}
    goal_sql = 'SELECT * FROM journey_goals' + (' WHERE published=1' if public else '') + ' ORDER BY year DESC, position ASC, id ASC'
    for row in c.execute(goal_sql):
        goal = _parse_goal(row, public=public, updates=updates_by_goal.get(row['id'], []) if not public else None)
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
        totals['goal_updates_total'] = 0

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
            goal_summary['avg_progress'] = round(sum(g['progress'] for g in goals) / len(goals)) if goals else 0
            goal_summary['updates_count'] = sum(len(g['updates']) for g in goals)
            totals['private_count'] += counts['private']
            totals['goals_private'] += goal_summary['private']
            totals['goal_updates_total'] += goal_summary['updates_count']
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
    record = clean_goal(data, existing_progress=existing['progress'])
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
    c.execute('DELETE FROM journey_goal_updates WHERE goal_id=?', (goal_id,))
    c.execute('DELETE FROM journey_goals WHERE id=?', (goal_id,))
    audit(c, 'delete', 'journey_goals', goal_id, before, None)
    return {'id': goal_id, 'deleted': True}


def add_goal_update(c, goal_id, data, audit):
    existing = c.execute('SELECT * FROM journey_goals WHERE id=?', (goal_id,)).fetchone()
    if not existing:
        raise LookupError('Year goal not found.')
    cleaned = clean_goal_update(data, existing['status'])
    now = _now_text()
    update_record = {
        'goal_id': goal_id,
        'recorded_date': cleaned['recorded_date'],
        'progress': cleaned['progress'],
        'learned': cleaned['learned'],
        'created_at': now,
    }
    fields = list(update_record)
    update_id = c.execute(
        f"INSERT INTO journey_goal_updates ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)})",
        list(update_record.values()),
    ).lastrowid
    audit(c, 'create', 'journey_goal_updates', update_id, None, update_record)

    before_goal = dict(existing)
    c.execute(
        'UPDATE journey_goals SET progress=?, status=?, updated_at=? WHERE id=?',
        (cleaned['progress'], cleaned['status'], now, goal_id),
    )
    after_goal = {**before_goal, 'progress': cleaned['progress'], 'status': cleaned['status'], 'updated_at': now}
    audit(c, 'update', 'journey_goals', goal_id, before_goal, after_goal)

    journey_entry_id = None
    if cleaned['log_to_journey']:
        entry_date = cleaned['recorded_date'] if cleaned['recorded_date'].startswith(f"{existing['year']}-") else ''
        entry_title = f"{existing['title']} ({cleaned['progress']}%)"[:160]
        entry_summary = cleaned['learned'][:700]
        entry_details = cleaned['learned'] if len(cleaned['learned']) > 700 else ''
        entry_record = {
            'year': existing['year'],
            'entry_date': entry_date,
            'kind': 'learned',
            'title': entry_title,
            'summary': entry_summary,
            'details': entry_details,
            'tags': existing['category'],
            'link': '',
            'images': json.dumps([]),
            'published': 0,
            'position': 0,
            'updated_at': now,
        }
        e_fields = list(entry_record)
        journey_entry_id = c.execute(
            f"INSERT INTO journey_entries ({','.join(e_fields)}) VALUES ({','.join('?' for _ in e_fields)})",
            list(entry_record.values()),
        ).lastrowid
        audit(c, 'create', 'journey_entries', journey_entry_id, None, entry_record)

    return {
        'id': update_id,
        'goal_id': goal_id,
        'progress': cleaned['progress'],
        'status': cleaned['status'],
        'journey_entry_id': journey_entry_id,
    }


def delete_goal_update(c, update_id, audit):
    existing = c.execute('SELECT * FROM journey_goal_updates WHERE id=?', (update_id,)).fetchone()
    if not existing:
        raise LookupError('Goal progress update not found.')
    before = dict(existing)
    c.execute('DELETE FROM journey_goal_updates WHERE id=?', (update_id,))
    audit(c, 'delete', 'journey_goal_updates', update_id, before, None)
    return {'id': update_id, 'deleted': True}
