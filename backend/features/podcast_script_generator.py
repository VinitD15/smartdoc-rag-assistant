import asyncio
import re
from typing import Dict, List, Optional, Set, Tuple
from services.llm_service import LLMService
from core.config import Config



# DOCUMENT TYPE DETECTION

def _detect_doc_type(text: str) -> str:
    t = text.lower()
    if sum(1 for kw in ('abstract', 'methodology', 'references', 'conclusion',
                        'introduction', 'results', 'discussion', 'hypothesis') if kw in t) >= 3:
        return 'research'
    if sum(1 for kw in ('revenue', 'profit', 'loss', 'quarter', 'fiscal', 'earnings',
                        'balance sheet', 'income', 'ebitda') if kw in t) >= 3:
        return 'financial'
    if sum(1 for kw in ('chapter', 'exercise', 'comprehension', 'lesson', 'textbook',
                        'ncert', 'cbse', 'activity', 'fill in', 'answer') if kw in t) >= 3:
        return 'textbook'
    if sum(1 for kw in ('configuration', 'installation', 'api', 'function', 'module',
                        'parameter', 'syntax', 'version', 'deploy') if kw in t) >= 3:
        return 'technical'
    if sum(1 for kw in ('reported', 'according to', 'spokesperson', 'announced',
                        'confirmed', 'sources say') if kw in t) >= 2:
        return 'news'
    return 'general'



# TITLE / TOPIC BLACKLIST
# Words/phrases that should NEVER become the podcast topic


_TITLE_BLACKLIST = frozenset({
    'references', 'bibliography', 'index', 'appendix', 'glossary',
    'acknowledgements', 'acknowledgments', 'preface', 'foreword',
    'table of contents', 'contents', 'abstract', 'keywords', 'notes',
    'endnotes', 'footnotes', 'further reading', 'see also', 'sources',
    'works cited', 'citations', 'permissions', 'copyright', 'disclaimer',
    'about the author', 'about the authors', 'contact', 'colophon',
    'errata', 'addendum', 'supplement', 'annex',
    # Digital/technical section noise
    'login', 'sign in', 'sign up', 'register', 'dashboard', 'settings',
    'preferences', 'profile', 'account', 'password', 'username',
    'preference setup', 'getting started', 'quick start', 'overview',
    'introduction', 'conclusion', 'summary',
})


def _is_blacklisted_title(candidate: str) -> bool:
    """Return True if this text should never be used as podcast title/topic."""
    if not candidate:
        return True
    c = candidate.strip().lower().rstrip('.,;:')
    # Exact match
    if c in _TITLE_BLACKLIST:
        return True
    # Single-word from blacklist
    words = c.split()
    if len(words) == 1 and c in _TITLE_BLACKLIST:
        return True
    # Attribution lines
    if re.match(r'^(designed|written|created|published|compiled|edited|authored)\s+by\b', c):
        return True
    # URL / filepath
    if re.search(r'https?://|www\.|\.com|\.org|\.pdf|\.docx', c):
        return True
    # Looks like a figure/table caption
    if re.match(r'^(figure|fig\.?|table|chart|graph|image|photo)\s*\d', c):
        return True
    return False


# ──
# NOISE / EXERCISE FILTERS
# ──

_EXERCISE_HEADERS = re.compile(
    r'^(Oral Comprehension|Thinking about|Speaking and Writing|Speaking|Writing|'
    r'Group Discussion|Thinking about the Poem|Thinking about the Text|'
    r'Thinking about Language|In This Lesson|What We Have Done|What You Can Do|'
    r'Fact File|How to Reach|Activity|Collocations|Homophones|Glossary|'
    r'In groups|Reprint\s+\d{4}|Let\'?s?\s+(discuss|talk|think|write|read)|'
    r'Work in (pairs|groups)|Do you know|Note:|Note\s+that)',
    re.IGNORECASE,
)

_NOISE_PATTERNS = [
    re.compile(r'^\d+\.\s+(What|Why|How|Where|When|Who|Is|Are|Can|Do|Does|Which|'
               r'Match|Tick|Find|Now|Here|Complete|Notice|Read|Write|Look|'
               r'Compare|Think|You may|In groups|Collect|There are|Fill|Choose|'
               r'Answer|Identify|State|Explain|Describe|Define|List|Name)', re.IGNORECASE),
    re.compile(r'^\((i{1,3}|iv|v|vi|vii|viii|ix|x)\)\s', re.IGNORECASE),
    re.compile(r'^(By Air|By Rail|By Road|By Sea)\b', re.IGNORECASE),
    re.compile(r'^\[Source:', re.IGNORECASE),
    re.compile(r'^Reprint\s+\d{4}', re.IGNORECASE),
    re.compile(r'^\s*[-–—]\s*$'),
    re.compile(r'^[A-Z][a-z]+\s+[A-Z][a-z]+\s*$'),
    re.compile(r'^\d+\s*$'),
    re.compile(r'^[Qq]\.\s'),
    re.compile(r'^[Aa]ns(?:wer)?\s*[:\.]\s*$'),
    re.compile(r'Look at these words', re.IGNORECASE),
    re.compile(r'^verb\s+given\s+in\s+brackets', re.IGNORECASE),
    re.compile(r'over by through out up down', re.IGNORECASE),
    re.compile(r'(formerly known as|we would like to thank|acknowledgement|acknowledgment|'
               r'dedicated to|this thesis|submitted in partial|department of|'
               r'college of|institute of engineering)', re.IGNORECASE),
    # Exercise / question starters
    re.compile(r'^(Write a note|Write notes|Make notes|Write about|Describe the|'
               r'Explain (how|why|what|the)|What (steps|factors|role|was|were|is|are)|'
               r'How (did|do|does|was|were)|Why (did|do|does|was|were)|'
               r'Who (was|were|is|are)|When (did|was|were)|Where (did|was|were))',
               re.IGNORECASE),
]

_NOISE_FIRST_WORDS = {
    'oral', 'comprehension', 'check', 'activity', 'discuss', 'class',
    'thinking', 'language', 'collocations', 'homophones', 'glossary',
    'reprint', 'writing', 'speaking', 'exercise', 'worksheet', 'task',
}

# Section headings that indicate "stop collecting useful content"
_STOP_SECTIONS = re.compile(
    r'^(References|Bibliography|Works\s+Cited|Further\s+Reading|'
    r'See\s+Also|End\s+Notes|Endnotes|Foot\s*Notes|Appendix|'
    r'Acknowledgements|Acknowledgments|Index|Permissions|Copyright)\s*$',
    re.IGNORECASE,
)


def _is_noise(line: str) -> bool:
    s = line.strip()
    if not s or len(s) < 5:
        return True
    if s.endswith('?') and len(s.split()) < 20:
        return True
    if s.count('?') >= 2:
        return True
    low = s.lower()
    if 'reprint' in low or 'exercise' in low or 'question' in low or 'answers' in low:
        return True
    for pat in _NOISE_PATTERNS:
        if pat.search(s):
            return True
    first = s.lower().split()[0] if s.split() else ''
    return first in _NOISE_FIRST_WORDS


def _clean_document(raw_text: str) -> str:
    lines = raw_text.split('\n')
    clean: List[str] = []
    in_exercise = False
    in_references = False   # NEW: stop collecting after References heading
    prev_blank = False

    def _is_exercise_line(s: str) -> bool:
        low = s.lower()
        if s.count('?') >= 1 and (re.search(r'\d+\.', s) or s.count('?') >= 2):
            return True
        if any(token in low for token in (
            'exercise', 'question', 'questions', 'answer', 'answers',
            'tick', 'fill in', 'match', 'choose the', 'write a paragraph',
            'discuss', 'work in pairs', 'work in groups', 'reprint', 'worksheet'
        )):
            return True
        if re.match(r'^[ivxIVX]{1,4}\.', s.strip()):
            return True
        return False

    for line in lines:
        s = line.strip()
        if not s:
            if not prev_blank:
                clean.append('')
            in_exercise = False
            prev_blank = True
            continue
        prev_blank = False

        # Stop collecting at references/bibliography sections
        if _STOP_SECTIONS.match(s):
            in_references = True
            continue
        if in_references:
            continue

        if _EXERCISE_HEADERS.match(s):
            in_exercise = True
            continue
        if in_exercise:
            if len(s) > 60 and not s.endswith('?') and not _is_noise(line):
                in_exercise = False
                clean.append(line)
            continue
        if _is_exercise_line(s):
            continue
        if _is_noise(line):
            continue
        clean.append(line)

    return '\n'.join(clean)



# TOPIC KEYWORD EXTRACTION

_TOPIC_STRIP_PHRASES = re.compile(
    r'^(prepare\s+a\s+podcast\s+(on|about)\s+(the\s+)?(topic\s+(of|on)\s+)?|'
    r'create\s+a\s+podcast\s+(on|about)\s+(the\s+)?(topic\s+(of|on)\s+)?|'
    r'generate\s+a\s+podcast\s+(on|about)\s+(the\s+)?(topic\s+(of|on)\s+)?|'
    r'make\s+a\s+podcast\s+(on|about)\s+(the\s+)?(topic\s+(of|on)\s+)?|'
    r'podcast\s+(on|about)\s+(the\s+)?(topic\s+(of|on)\s+)?|'
    r'topic\s+(of|on|is|:)\s+|'
    r'focus\s+on\s+|focusing\s+on\s+|'
    r'about\s+|on\s+)',
    re.IGNORECASE,
)

_TOPIC_STRIP_SUFFIX = re.compile(
    r'\s*(it should (contain|cover|include|have).*|'
    r'with all.*|including all.*|covering all.*|'
    r'all (the\s+)?(important|key|main|major|critical)\s*(topics|points|aspects|details).*)',
    re.IGNORECASE,
)


def _parse_topic_keywords(topic_raw: str) -> Tuple[str, List[str]]:
    t = topic_raw.strip()
    t = _TOPIC_STRIP_SUFFIX.sub('', t).strip()
    t_stripped = _TOPIC_STRIP_PHRASES.sub('', t).strip()
    topic_clean = (t_stripped if t_stripped and len(t_stripped) >= 2 else t).rstrip('.,;!').strip()

    stop = {'the', 'a', 'an', 'and', 'or', 'of', 'in', 'on', 'at', 'to', 'for',
            'with', 'by', 'its', 'their', 'this', 'that', 'is', 'are', 'was',
            'it', 'be', 'as', 'from', 'all', 'about', 'which', 'how', 'what'}
    words = [w.lower().rstrip('.,;') for w in topic_clean.split() if len(w) > 2]
    keywords = [w for w in words if w not in stop]

    expanded = []
    for kw in keywords:
        expanded.append(kw)
        if kw.endswith('s') and len(kw) > 4:
            expanded.append(kw[:-1])

    return topic_clean, list(dict.fromkeys(expanded))


# ──
# TOPIC FILTER
# ──

def _topic_relevance_score(text: str, keywords: List[str]) -> float:
    if not keywords:
        return 1.0
    t_lower = text.lower()
    hits = sum(1 for kw in keywords if kw in t_lower)
    if hits == 0:
        return 0.0
    return min(1.0, hits / max(1, len(keywords) * 0.4))


def _filter_to_topic(paragraphs: List[str], keywords: List[str],
                     threshold: float = 0.35) -> List[str]:
    if not keywords:
        return paragraphs
    scored = [(p, _topic_relevance_score(p, keywords)) for p in paragraphs]
    ranked = sorted(scored, key=lambda x: x[1], reverse=True)
    best_score = ranked[0][1] if ranked else 0.0

    result = [p for p, s in ranked if s >= threshold]
    if len(result) >= 3:
        result_set = {id(p) for p in result}
        return [p for p in paragraphs if id(p) in result_set]

    for relaxed in (0.25, 0.18):
        result = [p for p, s in ranked if s >= relaxed]
        if len(result) >= 3:
            result_set = {id(p) for p in result}
            return [p for p in paragraphs if id(p) in result_set]

    result = [p for p, s in ranked if s > 0]
    if result:
        result_set = {id(p) for p in result}
        return [p for p in paragraphs if id(p) in result_set]

    if keywords and best_score == 0:
        return []
    return [p for p, _ in ranked[:3]] if not keywords else []


def _guess_title_keywords(clean_text: str) -> Tuple[Optional[str], List[str]]:
    """Heuristic title extraction — skips blacklisted section headers."""
    lines = clean_text.split('\n')
    for i, raw in enumerate(lines[:40]):
        s = raw.strip()
        if not s:
            continue
        if _is_blacklisted_title(s):
            continue
        if (s.isupper() and 4 < len(s) < 120) or (
            i < 20 and 8 < len(s) < 120
            and not s.endswith('.') and not s.endswith('?')
            and s[0].isupper()
        ):
            title = s.title() if s.isupper() else s
            _, kws = _parse_topic_keywords(title)
            if kws:
                return title, kws
    return None, []


def _find_topic_section(clean_text: str, keywords: List[str],
                        window_chars: int = 3500) -> str:
    if not keywords:
        return clean_text[:window_chars]
    paras = [p.strip() for p in re.split(r'\n{2,}', clean_text) if len(p.strip()) > 30]
    if not paras:
        return clean_text[:window_chars]
    scores = [_topic_relevance_score(p, keywords) for p in paras]
    best_idx = max(range(len(scores)), key=lambda i: scores[i])
    if scores[best_idx] == 0:
        return clean_text[:window_chars]
    MAX_CHARS = min(window_chars, 4000)
    collected: List[str] = []
    total = 0
    start = best_idx
    for i in range(best_idx, -1, -1):
        if scores[i] >= 0.1 or i == best_idx:
            start = i
            if total + len(paras[i]) > MAX_CHARS:
                break
            total += len(paras[i])
        elif i < best_idx - 3:
            break
    total = 0
    for i in range(start, len(paras)):
        if total + len(paras[i]) > MAX_CHARS:
            break
        if scores[i] >= 0.1 or i == best_idx:
            collected.append(paras[i])
            total += len(paras[i])
        elif i > best_idx + 4:
            break
    return '\n\n'.join(collected) if collected else clean_text[:window_chars]


# ──
# CONTENT EXTRACTION
# ──

def _extract_content(clean_text: str, topic_clean: str, keywords: List[str],
                     doc_type: str = 'general') -> Dict:
    content = {
        'title': None, 'doc_type': doc_type, 'topic': topic_clean,
        'paragraphs': [], 'stats': [], 'facts': [], 'definitions': [],
        'examples': [], 'quotes': [], 'names': [], 'limitations': [],
        'conclusions': [], 'processes': [], 'comparisons': [], 'all_sentences': [],
    }
    lines = clean_text.split('\n')

    for i, raw in enumerate(lines[:30]):
        s = raw.strip()
        if not s or _is_blacklisted_title(s):
            continue
        if (s.isupper() and 4 < len(s) < 100) or \
           (i < 15 and 8 < len(s) < 120 and not s.endswith('.') and
                not s.endswith('?') and s[0].isupper()):
            content['title'] = s.title() if s.isupper() else s
            break

    all_paras: List[str] = []
    for raw in lines:
        s = raw.strip()
        if not s or len(s) < 10:
            continue
        if re.search(
            r'\d+(\.\d+)?(\s*(%|per\s*cent|crore|lakh|million|billion|thousand'
            r'|km|acre|metre|meter|feet|foot|inch|year|century|B\.C|AD|'
            r'hours?|minutes?|kg|tons?|°|degrees?))',
            s, re.IGNORECASE
        ) and 15 < len(s) < 300:
            content['stats'].append(s)
        if re.search(
            r'\b(first|only|largest|smallest|oldest|newest|highest|lowest|'
            r'famous|unique|known|important|significant|notable|special|'
            r'one of|most|best|decorated|permitted|inhabited|home to|'
            r'renowned|celebrated|considered|regarded|believed)\b',
            s, re.IGNORECASE
        ) and 25 < len(s) < 300:
            content['facts'].append(s)
        if re.search(
            r'\b(is\s+(a|an|the)\b|refers?\s+to|means?|defined?\s+as|'
            r'known\s+as|called\b|termed\b)\b',
            s, re.IGNORECASE
        ) and 20 < len(s) < 300:
            content['definitions'].append(s)
        if re.search(
            r'\b(for\s+example|such\s+as|like\b|including\b|for\s+instance|'
            r'e\.g\.|namely|among\s+them|these\s+include)\b',
            s, re.IGNORECASE
        ) and 20 < len(s) < 300:
            content['examples'].append(s)
        if ('"' in s or "'" in s or '\u201c' in s) and 20 < len(s) < 300:
            content['quotes'].append(s)
        if re.search(
            r'\b(compared\s+to|unlike|whereas|while\b|on\s+the\s+other\s+hand|'
            r'in\s+contrast|similarly|however\b|nevertheless)\b',
            s, re.IGNORECASE
        ) and 25 < len(s) < 300:
            content['comparisons'].append(s)
        if re.search(
            r'\b(first(ly)?|second(ly)?|third(ly)?|then\b|next\b|finally\b|'
            r'step\s+\d|phase\s+\d|stage\s+\d|begin\s+by|start\s+with|'
            r'followed\s+by|results?\s+in)\b',
            s, re.IGNORECASE
        ) and 20 < len(s) < 300:
            content['processes'].append(s)
        if re.search(
            r'\b(however|although|despite|but\b|challenge|limitation|'
            r'problem|issue|difficult|yet\b|still\b|nevertheless|'
            r'concern|risk|drawback|disadvantage)\b',
            s, re.IGNORECASE
        ) and 25 < len(s) < 300:
            content['limitations'].append(s)
        if re.search(
            r'\b(therefore|thus|hence|conclude|summary|overall|'
            r'finally\b|in\s+short|as\s+a\s+result|it\s+is\s+clear|'
            r'in\s+conclusion|to\s+sum\s+up|ultimately)\b',
            s, re.IGNORECASE
        ) and 25 < len(s) < 300:
            content['conclusions'].append(s)
        if len(s) > 70:
            if '?' not in s or s.count('?') <= 1:
                all_paras.append(s)
        sentences = re.split(r'(?<=[.!])\s+', s)
        for sent in sentences:
            if len(sent.strip()) > 40:
                content['all_sentences'].append(sent.strip())

    if keywords:
        content['paragraphs'] = _filter_to_topic(all_paras, keywords)
        for key in ('stats', 'facts', 'definitions', 'examples', 'quotes',
                    'comparisons', 'processes', 'limitations', 'conclusions'):
            filtered = _filter_to_topic(content[key], keywords, threshold=0.25)
            content[key] = filtered if filtered else content[key][:5]
        content['all_sentences'] = _filter_to_topic(
            content['all_sentences'], keywords, threshold=0.25
        )
    else:
        content['paragraphs'] = all_paras

    # Ensure we always have some content even when filtering returns too little
    if len(content['all_sentences']) < 8 and all_paras:
        content['all_sentences'] = list(dict.fromkeys(content['all_sentences'] + all_paras))[:40]
    if len(content['paragraphs']) < 4 and all_paras:
        content['paragraphs'] = all_paras[:25]

    def _dedup(lst: List[str], max_items: int = 20) -> List[str]:
        seen: set = set()
        result = []
        for item in lst:
            key = item[:80].lower()
            if key not in seen:
                seen.add(key)
                result.append(item)
            if len(result) >= max_items:
                break
        return result

    for key in ('paragraphs', 'stats', 'facts', 'definitions', 'examples',
                'quotes', 'comparisons', 'processes', 'limitations', 'conclusions',
                'all_sentences'):
        content[key] = _dedup(content[key])

    return content


# ──
# SAFE TRUNCATION
# ──

def _safe_para(text: str, max_words: int = 65) -> str:
    words = text.split()
    if len(words) <= max_words:
        return text
    sentences = re.split(r'(?<=[.!])\s+', text)
    result = []
    total = 0
    for sent in sentences:
        sw = len(sent.split())
        if total + sw > max_words and result:
            break
        result.append(sent)
        total += sw
    return ' '.join(result) if result else ' '.join(words[:max_words]) + '…'


# ──
# DIALOG HELPERS
# ──

_SAM_TURN_OPENERS = [
    "So basically,",
    "Right, and the thing is,",
    "And here's what's significant —",
    "To put it in plain terms,",
    "What stood out here is that",
    "What's really important to understand is that",
    "The evidence shows that",
    "And the concrete detail is that",
    "When you dig into it,",
    "Here's what actually happened:",
    "Breaking it down,",
    "The part most people miss is that",
    "The numbers tell an interesting story:",
    "What's really striking is that",
    "In practice, this means that",
    "What's counterintuitive here is that",
    "And here's the key point —",
    "The research makes this clear:",
    "The way it actually works is that",
    "Here's what really matters —",
]

_SAM_CONNECTIVES = [
    " And ",
    " What's more, ",
    " In fact, ",
    " Beyond that, ",
    " Importantly, ",
    " Take, for example, the fact that ",
    " And to be specific, ",
    " The evidence shows that ",
    " What's particularly interesting is that ",
    " And here's where it gets specific — ",
]

_ALEX_REACTIONS = [
    "Okay — I did not expect that.",
    "Wait, that's more significant than I thought.",
    "That puts a completely different spin on it.",
    "Huh — so it's not what most people assume.",
    "That's the kind of detail that changes the whole picture.",
    "Okay, so that reframes everything.",
    "Right — so the conventional wisdom here is actually wrong?",
    "That's genuinely surprising. Why isn't this talked about more?",
    "That actually makes a lot of sense when you put it that way.",
    "I had no idea the scale of that.",
    "Okay. So the implications of that are pretty significant.",
    "That's wild — I would not have guessed that.",
    "So it's not as simple as it looks on the surface.",
    "That's the part that really changes how you think about it.",
    "Huh. Okay. That's actually a big deal.",
    "Wow — that's more striking than I expected.",
    "That number is remarkable.",
    "So the reality is quite different from the standard account.",
]

_ALEX_QUESTIONS = [
    "What's the angle most people completely miss?",
    "Let's go deeper — what's actually driving this?",
    "Is there hard data to back that up?",
    "How does that compare to what people typically expect?",
    "What are the real-world implications of that?",
    "What's the most counterintuitive thing here?",
    "Walk me through the specifics.",
    "What does that mean in practice?",
    "And how did it end up that way?",
    "Is that typical or is that an outlier?",
    "What else came up that surprised you?",
    "Any other angles worth exploring here?",
    "What's the broader implication of all this?",
    "So what's the mechanism behind that?",
    "Does that hold across different cases or just in specific situations?",
]

_PHASE_QUESTIONS: Dict[str, List[str]] = {
    'what_is': [
        "Walk me through what {subject} actually is and where it comes from.",
        "So how do you define {subject} — and why does the definition matter?",
        "Let's start from the beginning. What is {subject}, really?",
    ],
    'why_matters': [
        "Okay but why did this matter to ordinary people — not just scholars or rulers?",
        "Why was this such a significant development at the time?",
        "So what was actually at stake here for real people on the ground?",
    ],
    'data': [
        "Give me the concrete numbers — what does the data actually show?",
        "Those are striking claims. Is there hard evidence behind them?",
        "What are the actual figures that tell this story?",
    ],
    'examples': [
        "Can you make this concrete — a specific person, place, or moment that illustrates it?",
        "What's an example that really shows what you're describing in action?",
        "I need a specific case that makes this tangible.",
    ],
    'surprising': [
        "What's the angle on {subject} that most people would completely miss?",
        "Is there something counterintuitive here that would surprise people?",
        "What's the thing that gets left out of the standard account?",
    ],
    'challenges': [
        "Where did {subject} actually hit walls — what were the real complications?",
        "It can't all have been smooth. Where did things break down or create conflict?",
        "What were the tensions and setbacks the simple version leaves out?",
    ],
    'takeaway': [
        "So if someone only remembers one thing about {subject}, what should it be?",
        "What's the core of what someone should understand after hearing all this?",
        "How do you want people to think about {subject} differently after this conversation?",
    ],
}


def _get_phase_q(phase: str, subject: str, idx: int = 0) -> str:
    options = _PHASE_QUESTIONS.get(phase, _ALEX_QUESTIONS)
    q = options[idx % len(options)]
    return q.replace('{subject}', subject)


def _alex_reaction(idx: int) -> str:
    return _ALEX_REACTIONS[idx % len(_ALEX_REACTIONS)]


def _alex_question(idx: int) -> str:
    return _ALEX_QUESTIONS[idx % len(_ALEX_QUESTIONS)]


def _alex_q_for_content(text: str, idx: int = 0) -> str:
    if not text:
        return _alex_question(idx)
    t = text.lower()
    if any(w in t for w in ['%', 'per cent', 'million', 'billion', 'thousand', 'crore', 'lakh']):
        opts = ["Give me the actual numbers — what does the data really show?",
                "Those figures are striking. What's the full breakdown?",
                "What do those numbers actually mean in practice?"]
        return opts[idx % len(opts)]
    if any(w in t for w in ['however', 'but', 'challenge', 'difficult', 'problem', 'struggle', 'conflict']):
        opts = ["Where did this actually run into resistance or conflict?",
                "It can't all have been smooth — where did things break down?",
                "What were the real complications and setbacks?"]
        return opts[idx % len(opts)]
    if any(w in t for w in ['first', 'then', 'next', 'finally', 'step', 'phase', 'stage']):
        opts = ["Walk me through exactly how that unfolded.",
                "What was the sequence of events here?",
                "Take me through that step by step."]
        return opts[idx % len(opts)]
    if any(w in t for w in ['for example', 'such as', 'instance', 'including', 'namely']):
        opts = ["Can you give me a specific example that makes this concrete?",
                "What's the most vivid case that illustrates this?",
                "Is there a specific moment or person that really shows this?"]
        return opts[idx % len(opts)]
    if any(w in t for w in ['therefore', 'thus', 'conclude', 'result', 'hence', 'ultimately']):
        opts = ["So what are the real-world implications of all that?",
                "What should people actually take from this?",
                "Why does this matter beyond the immediate context?"]
        return opts[idx % len(opts)]
    return _alex_question(idx)


def _alex_reaction_for_content(prev_sam: str, idx: int = 0) -> str:
    if not prev_sam:
        return _alex_reaction(idx)
    t = prev_sam.lower()
    wc = len(prev_sam.split())
    has_number = bool(re.search(r'\d+', prev_sam))
    has_pct = any(w in t for w in ['%', 'per cent', 'million', 'billion', 'thousand', 'crore'])
    if has_number and has_pct:
        opts = ["Wait — I had no idea the scale of that.",
                "Those numbers are more striking than I expected.",
                "Okay, that puts a completely different spin on it.",
                "That's wild — I would not have guessed those figures."]
        return opts[idx % len(opts)]
    if wc > 60:
        opts = ["That's genuinely more complex than I assumed.",
                "Okay — so the conventional wisdom here is actually incomplete.",
                "That's the kind of detail that changes the whole picture.",
                "So it's not as simple as it looks on the surface."]
        return opts[idx % len(opts)]
    if any(w in t for w in ['first', 'only', 'unique', 'largest', 'oldest', 'highest']):
        opts = ["Huh — so that's actually quite exceptional.",
                "I had no idea it was that significant.",
                "That's the kind of fact that reframes everything."]
        return opts[idx % len(opts)]
    return _alex_reaction(idx)


def _good_sentences(lst: List[str], min_words: int = 8, max_words: int = 80) -> List[str]:
    result = []
    for item in lst:
        words = item.split()
        text = item.strip()
        if not (min_words <= len(words) <= max_words):
            continue
        if '?' in item:
            continue
        if not text or text[-1] not in '.!,:;':
            continue
        if text.count('  ') > 2 or text.count('...') > 1:
            continue
        bad_starts = ['Se ', 'se ', 'nd ', ' nd', 'Th ', 'Wh ', 'Ht ', 'Hm ']
        if any(text.startswith(pat) for pat in bad_starts) and len(words) < 20:
            continue
        first_word = words[0] if words else ''
        if len(first_word) == 1 or first_word.lower() in ('ndx', 'xid', 'snd', 'nd'):
            continue
        result.append(item)
    return result


def _near_dedup(lst: List[str], window: int = 60) -> List[str]:
    seen: set = set()
    result = []
    for item in lst:
        key = re.sub(r'\s+', ' ', item[:window].lower().strip())
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def _require_keyword_hits(items: List[str], keywords: List[str],
                          threshold: float = 0.18) -> List[str]:
    if not keywords:
        return items
    filtered = [s for s in items if _topic_relevance_score(s, keywords) >= threshold]
    return filtered if filtered else items


def _build_fact_sheet(content: Dict, topic_excerpt: str, topic: str,
                      max_chars: int = 4000) -> str:
    lines: List[str] = []
    total = 0

    def _add(label: str, items: List[str], limit: int = 5, max_w: int = 180):
        nonlocal total
        for item in items[:limit]:
            snippet = _safe_para(item, max_words=max_w // 5)[:max_w]
            entry = f"  [{label}] {snippet}"
            lines.append(entry)
            total += len(entry)
            if total > max_chars:
                return

    _add('FACT',       content['facts'][:8],      limit=8)
    _add('STAT',       content['stats'][:6],       limit=6)
    _add('DEFINITION', content['definitions'][:5], limit=5)
    _add('EXAMPLE',    content['examples'][:5],    limit=5)
    _add('COMPARISON', content['comparisons'][:4], limit=4)
    _add('PROCESS',    content['processes'][:4],   limit=4)
    _add('QUOTE',      content['quotes'][:3],      limit=3)
    _add('CHALLENGE',  content['limitations'][:4], limit=4)
    _add('CONCLUSION', content['conclusions'][:4], limit=4)

    if total < max_chars * 0.7:
        for p in content['paragraphs'][:8]:
            snippet = _safe_para(p, 50)
            entry = f"  [DETAIL] {snippet}"
            lines.append(entry)
            total += len(entry)
            if total > max_chars:
                break

    if not lines:
        for s in content['all_sentences'][:15]:
            lines.append(f"  [INFO] {s[:180]}")

    return '\n'.join(lines) if lines else "  (insufficient content found for this topic)"


# ──
# CONSECUTIVE-SPEAKER CLEANER
# ──

def _remove_consecutive_same_speaker(segments: List[Dict]) -> List[Dict]:
    """Merge consecutive same-speaker segments — safety net for any path."""
    if not segments:
        return segments
    result = [dict(segments[0])]
    for seg in segments[1:]:
        if seg['speaker'] == result[-1]['speaker']:
            result[-1]['text'] = result[-1]['text'].rstrip() + ' ' + seg['text']
        else:
            result.append(dict(seg))
    return result


# ──
# MAIN CLASS
# ──

class PodcastScriptGenerator:

    def __init__(self, llm_service: LLMService):
        self.llm   = llm_service
        self._opts = {
            **Config.get_params_for_task('podcast'),
            'temperature': 0.8,
        }
        self._opts.pop('top_k', None)
        print("✓ Podcast Script Generator initialized (v8 — Atomic Exchanges)")

    async def generate_script(
        self,
        text: str,
        duration_minutes: int = 5,
        style: str = "conversational",
        topic: str = "",
    ) -> Dict:
        target_words = duration_minutes * 150
        topic_raw    = (topic or "").strip()
        topic_clean, keywords = _parse_topic_keywords(topic_raw) if topic_raw else ("", [])

        print(f"\n{'='*70}")
        print(f"🎙️  PODCAST SCRIPT GENERATOR v8")
        print(f"Duration : {duration_minutes} min (~{target_words} words)")
        if topic_clean:
            print(f"Topic    : '{topic_clean}'  keywords={keywords[:5]}")
        print(f"{'='*70}")

        clean = _clean_document(text)

        # Blacklist check on explicit topic
        if topic_clean and _is_blacklisted_title(topic_clean):
            print(f"   Topic '{topic_clean}' is blacklisted — ignoring it")
            topic_clean = ""
            keywords    = []

        fallback_title, fallback_kws = _guess_title_keywords(clean)
        if len(keywords) < 2 and fallback_kws:
            keywords = fallback_kws
            if not topic_clean:
                topic_clean = fallback_title or topic_clean
        if not topic_clean and fallback_title:
            topic_clean = fallback_title

        # Ensure resolved topic_clean is also not blacklisted
        if topic_clean and _is_blacklisted_title(topic_clean):
            print(f"   Resolved title '{topic_clean}' still blacklisted — scanning deeper")
            topic_clean = ""
            keywords    = []
            for raw in clean.split('\n')[3:60]:
                s = raw.strip()
                if not s or _is_blacklisted_title(s):
                    continue
                if 8 < len(s) < 120 and s[0].isupper() and not s.endswith('.') and not s.endswith('?'):
                    _, kws = _parse_topic_keywords(s)
                    if kws:
                        topic_clean = s
                        keywords    = kws
                        print(f"  Found: '{topic_clean}'")
                        break

        doc_type = _detect_doc_type(clean)
        print(f"Doc type : {doc_type}")

        topic_excerpt = _find_topic_section(clean, keywords) if keywords else clean[:3500]
        content       = _extract_content(clean, topic_clean, keywords, doc_type)
        print(
            f" Paras:{len(content['paragraphs'])}  "
            f"Facts:{len(content['facts'])}  "
            f"Stats:{len(content['stats'])}  "
            f"Defs:{len(content['definitions'])}  "
            f"Sents:{len(content['all_sentences'])}"
        )
        fact_sheet = _build_fact_sheet(content, topic_excerpt, topic_clean)

        # Attempt 1: Full LLM
        script_data = None
        try:
            print("  🤖  LLM script generation…")
            script_data = await asyncio.wait_for(
                self._llm_generate(
                    content=content, fact_sheet=fact_sheet,
                    topic_excerpt=topic_excerpt, topic_clean=topic_clean,
                    keywords=keywords, target_words=target_words,
                    style=style, doc_type=doc_type,
                ),
                timeout=120,
            )
        except asyncio.TimeoutError:
            print("   LLM timeout — trying compact prompt…")
        except Exception as e:
            err_str = str(e).lower()
            if 'rate' in err_str or '429' in err_str:
                print("   Rate limit — waiting 8s…")
                await asyncio.sleep(8)
            else:
                print(f"   LLM error: {e}")

        if script_data and script_data.get('segments') and len(script_data['segments']) >= 14:
            result = self._enhance(script_data, topic_clean)
            if self._validate(result):
                print(f" LLM script: {len(result['segments'])} segs, {result['word_count']} words")
                return result

        # ── Attempt 2: Compact LLM ────────────────────────────────────────────
        if not (script_data and script_data.get('segments') and len(script_data['segments']) >= 14):
            try:
                print("   Compact LLM attempt…")
                script_data = await asyncio.wait_for(
                    self._llm_generate_compact(
                        content=content, topic_excerpt=topic_excerpt,
                        topic_clean=topic_clean, keywords=keywords,
                        target_words=target_words, doc_type=doc_type,
                        style=style,
                    ),
                    timeout=90,
                )
            except asyncio.TimeoutError:
                print("   Compact LLM timed out — using smart fallback")
            except Exception as e:
                print(f"   Compact LLM error: {e}")

        if script_data and script_data.get('segments') and len(script_data['segments']) >= 14:
            result = self._enhance(script_data, topic_clean)
            if self._validate(result):
                print(f"  LLM compact: {len(result['segments'])} segs, {result['word_count']} words")
                return result

        # ── Smart fallback ────────────────────────────────────────────────────
        print("  Smart fallback (atomic exchange mode)…")
        result = self._smart_fallback(
            content=content, fact_sheet=fact_sheet,
            topic_excerpt=topic_excerpt, topic_clean=topic_clean,
            keywords=keywords, target_words=target_words,
            doc_type=doc_type,
        )
        result = self._enhance(result, topic_clean)
        print(f" Fallback: {len(result['segments'])} segs, {result['word_count']} words")

        if self._validate(result) or len(result.get('segments', [])) >= 10:
            if result['word_count'] < int(target_words * 0.8):
                polished = await self._polish_script(
                    draft=result, fact_sheet=fact_sheet, topic_excerpt=topic_excerpt,
                    topic_clean=topic_clean, keywords=keywords, target_words=target_words,
                )
                if polished:
                    print(f"  Polished: {len(polished['segments'])} segs, {polished['word_count']} words")
                    return polished
            return result

        return result

    
    # FULL LLM PROMPT
    

    async def _llm_generate(self, content, fact_sheet, topic_excerpt,
                             topic_clean, keywords, target_words, style, doc_type) -> Optional[Dict]:
        num_exchanges = max(16, target_words // 50)
        subject       = topic_clean if topic_clean else (content.get('title') or "the document")

        style_note = {
            'educational':    "Sam gives structured explanations with real facts and relatable analogies.",
            'interview':      "Alex is the interviewer probing deep; Sam gives expert answers with data.",
            'conversational': "Both speak casually; Sam explains with vivid analogies and specific examples.",
        }.get(style, "Natural back-and-forth; Sam explains with specific examples and data from the source.")

        dtype_note = {
            'research':  "Reference methodology, results tables, percentages, and real-world implications.",
            'financial': "Reference specific numbers, trends, what they mean for stakeholders.",
            'textbook':  "Explain key concepts clearly, give relatable examples, connect to bigger picture.",
            'technical': "Translate technical jargon into relatable analogies anyone can follow.",
            'news':      "Discuss the event, its context, why it matters, who is affected.",
            'general':   "Discuss the main themes, key insights, and what makes this genuinely interesting.",
        }.get(doc_type, "Cover main themes and key insights from the source material.")

        kw_line = ""
        if keywords:
            kw_line = (f"\n⚠️  TOPIC LOCK: This podcast covers ONLY \"{subject}\".\n"
                       f"     Focus keywords: {', '.join(keywords[:8])}\n"
                       f"     EVERY exchange must relate to these keywords.\n")

        prompt = f"""You are writing a real educational podcast script for "The Deep Dive."
Target: {num_exchanges} exchanges.
{kw_line}
━━━━━━━━ HOSTS ━━━━━━━━
ALEX (host1): Curious. 15-35 word turns. Reactions VARY every turn. Never repeat same phrase.
SAM (host2): Expert. MINIMUM 40 words per turn. 2-4 connected document sentences with specific details.
━━━━━━━━━━━━━━━━━━━━━━━

━━━━━━━━ EXAMPLE FORMAT ━━━━━━━━
Alex: What really grabbed me was customs duties at each border crossing could reach 5 per cent. For merchants crossing multiple borders, that compounds enormously.
Sam: That's a great starting point. The formation of early nationalist groups like Young Italy laid the groundwork for a broader movement across Europe. Many people lived under a patchwork of different rulers and duties that made everyday trade expensive. Take Friedrich List, Professor of Economics at the University of Tübingen, who argued that a unified Germany would be far more competitive than fragmented states.
Alex: Wow — 5 per cent compounding over multiple borders must have been crippling for trade.
Sam: Exactly. Art and culture played a role too — Frédéric Sorrieu's prints visualised people from different nations gathered together, each identified by their unique flags and national costume.
━━━━━━━━━━━━━━━━━━━━━━━

━━━━━━━━ SOURCE TEXT ━━━━━━━━
{topic_excerpt[:2500]}
━━━━━━━━━━━━━━━━━━━━━━━

━━━━━━━━ KEY FACTS ━━━━━━━━
{fact_sheet}
━━━━━━━━━━━━━━━━━━━━━━

DOC TYPE: {doc_type.upper()} — {dtype_note}
STYLE: {style_note}

STRUCTURE: hook → what-is-it → why-it-mattered → data/evidence → examples → surprising-angle → challenges → takeaway

STRICT RULES:
1. Every fact from Source Text and Key Facts ONLY. Zero invented knowledge.
2. Sam turns: 40-90 words, ≥2 specific details (number, name, place, date) per turn.
3. Alex reactions: vary every single turn — never repeat same phrase twice.
4. No "Welcome", "Hello", "Today we discuss". Start mid-conversation.
5. FORMAT: ONLY "Alex: text" or "Sam: text" lines. No asterisks, no stage directions.
6. Write exactly {num_exchanges} exchanges, strictly alternating Alex/Sam.

Alex opens with most surprising fact about {subject}:
Alex:"""

        response = await self.llm.generate(
            prompt,
            system=(
                "Write ONLY alternating podcast dialogue: 'Alex: ...' and 'Sam: ...' lines. "
                "Sam turns 40-90 words with 2-4 specific facts from source only. "
                "Alex varies reactions every turn — never same phrase twice. "
                "Every fact from source. Never invent outside knowledge."
            ),
            options={**self._opts, 'num_predict': min(4096, max(2500, target_words * 3))},
        )

        if not response or len(response.strip()) < 100:
            return None
        full = response.strip()
        if not re.match(r'^(Alex|Sam)\s*:', full, re.IGNORECASE):
            full = "Alex: " + full
        title = topic_clean if topic_clean else (content.get('title') or "Deep Dive")
        return self._parse_script(full, title)

    
    # COMPACT LLM PROMPT
    

    async def _llm_generate_compact(self, content, topic_excerpt,
                                     topic_clean, keywords, target_words,
                                     doc_type, style="conversational") -> Optional[Dict]:
        subject = topic_clean if topic_clean else (content.get('title') or "this topic")
        n_segs  = max(16, target_words // 50)

        all_facts = (
            content['facts'][:6] + content['stats'][:5] +
            content['definitions'][:3] + content['examples'][:3] +
            content['conclusions'][:2]
        )
        if keywords:
            topic_facts   = [f for f in all_facts if any(kw in f.lower() for kw in keywords)]
            other_facts   = [f for f in all_facts if f not in topic_facts]
            ordered_facts = (topic_facts + other_facts)[:16]
        else:
            ordered_facts = all_facts[:16]

        fact_lines = '\n'.join(f"- {f[:140]}" for f in ordered_facts)
        kw_line    = (f"Topic keywords: {', '.join(keywords[:8])}" if keywords else "")
        dtype_note = {
            'research': "Reference actual results and percentages.",
            'financial': "Reference specific figures.",
            'textbook': "Explain key concepts with real-world examples.",
            'technical': "Use plain-language analogies.",
            'news': "Cover the event, context, and why it matters.",
            'general': "Cover main themes and key insights.",
        }.get(doc_type, "Cover main themes and key insights.")

        prompt = f"""Write a {n_segs}-exchange educational podcast between Alex (curious host) and Sam (expert).
Topic: {subject}
{kw_line}
{dtype_note}

Source excerpt:
{topic_excerpt[:2200]}

Key facts (ONLY use these — never invent):
{fact_lines}

FORMAT EXAMPLE:
Alex: What really struck me was [surprising specific fact from source].
Sam: That's a great starting point. [Sentence 1 from source]. [Sentence 2 with specific detail]. Take, for example, [specific name/case/number from source].
Alex: [Short reaction 15-25 words]. [Follow-up question based on what Sam said]?
Sam: Exactly. [Sentence from source]. What's more, [sentence with specific detail]. [Another sentence].

RULES:
- Sam turns: 40-90 words. 2-4 sentences with specific names, numbers, places from source.
- Alex turns: 15-35 words. Varied reactions — NEVER repeat same phrase twice.
- No greetings. Start mid-conversation. Only "Alex: ..." and "Sam: ..." alternating.
- Zero invented facts. Never two consecutive Alex or two consecutive Sam turns.

Alex opens with the most surprising fact about {subject}:
Alex:"""

        response = await self.llm.generate(
            prompt,
            system=(
                f"Write only alternating podcast dialogue: 'Alex: ...' and 'Sam: ...' lines. "
                f"Sam turns 40-90 words with specifics from source only. "
                f"Alex varies reactions every turn. All content about {subject}. Never invent."
            ),
            options={**self._opts, 'num_predict': min(3200, max(2000, target_words * 2))},
        )

        if not response or len(response.strip()) < 80:
            return None
        full = response.strip()
        if not re.match(r'^(Alex|Sam)\s*:', full, re.IGNORECASE):
            full = "Alex: " + full
        title = topic_clean if topic_clean else (content.get('title') or "Deep Dive")
        return self._parse_script(full, title)

    # SMART FALLBACK — v8: ATOMIC EXCHANGES
 

    def _smart_fallback(self, content, fact_sheet, topic_excerpt,
                        topic_clean, keywords, target_words, doc_type) -> Dict:
        segments: List[Dict] = []
        subject = topic_clean or content.get('title') or "this topic"

        # Content pools 
        def _pool(key: str, min_w: int = 8, max_n: int = 15) -> List[str]:
            return _near_dedup(_good_sentences(content[key], min_words=min_w))[:max_n]

        facts = _pool('facts', 8, 18)
        stats = _pool('stats', 8, 14)
        defs  = _pool('definitions', 8, 12)
        exs   = _pool('examples', 8, 12)
        lims  = _pool('limitations', 8, 10)
        concs = _pool('conclusions', 8, 10)
        paras = _pool('paragraphs', 12, 22)
        sents = _pool('all_sentences', 10, 35)

        if keywords:
            facts = _require_keyword_hits(facts, keywords, 0.15) or facts
            stats = _require_keyword_hits(stats, keywords, 0.15) or stats
            defs  = _require_keyword_hits(defs,  keywords, 0.15) or defs
            exs   = _require_keyword_hits(exs,   keywords, 0.15) or exs
            lims  = _require_keyword_hits(lims,  keywords, 0.15) or lims
            concs = _require_keyword_hits(concs, keywords, 0.15) or concs
            paras = _require_keyword_hits(paras, keywords, 0.18) or paras
            sents = _require_keyword_hits(sents, keywords, 0.15) or sents

        longform: List[str] = _near_dedup(
            paras + [s for s in sents if s not in paras]
        )[:40]

        # Tier-4 fallback: direct sentences from topic_excerpt
        excerpt_sents: List[str] = []
        for sent in re.split(r'(?<=[.!?])\s+', topic_excerpt):
            s = sent.strip()
            if 30 < len(s) < 400 and len(s.split()) > 7 and '?' not in s:
                excerpt_sents.append(s)
        excerpt_sents = _near_dedup(excerpt_sents)[:30]

        # Usage tracking
        used: Set[str] = set()

        def _mark(item: str) -> None:
            if item:
                used.add(item[:65].lower())

        def _is_used(item: str) -> bool:
            return bool(item) and item[:65].lower() in used

        # Sam turn builder — 4-tier fallback 
        def _build_sam(*pools: List[str],
                       min_w: int = 40, max_w: int = 120,
                       opener_idx: int = 0) -> str:
            # Tier 1: provided pools
            candidates: List[str] = []
            seen_keys: Set[str] = set()
            for pool in pools:
                for item in (pool or []):
                    if _is_used(item):
                        continue
                    k = item[:65].lower()
                    if k not in seen_keys:
                        seen_keys.add(k)
                        candidates.append(item)
            # Tier 2: longform
            if len(candidates) < 2:
                for item in longform:
                    if _is_used(item):
                        continue
                    k = item[:65].lower()
                    if k not in seen_keys:
                        seen_keys.add(k)
                        candidates.append(item)
            # Tier 3: all sents
            if len(candidates) < 2:
                for item in sents:
                    if _is_used(item):
                        continue
                    k = item[:65].lower()
                    if k not in seen_keys:
                        seen_keys.add(k)
                        candidates.append(item)
            # Tier 4: excerpt sents (last resort)
            if len(candidates) < 1:
                for item in excerpt_sents:
                    if _is_used(item):
                        continue
                    k = item[:65].lower()
                    if k not in seen_keys:
                        seen_keys.add(k)
                        candidates.append(item)

            if not candidates:
                return ""

            pieces: List[str] = []
            total_w = 0
            for item in candidates:
                w = len(item.split())
                if total_w + w > max_w and pieces:
                    break
                pieces.append(item)
                _mark(item)
                total_w += w
                if total_w >= min_w:
                    break

            if not pieces:
                return ""

            opener = _SAM_TURN_OPENERS[opener_idx % len(_SAM_TURN_OPENERS)]

            if len(pieces) == 1:
                sent = pieces[0]
                if opener.endswith((',', '—', ':')):
                    sent_l = sent[0].lower() + sent[1:] if sent and sent[0].isupper() else sent
                    text = f"{opener} {sent_l}"
                else:
                    text = f"{opener} {sent}"
            else:
                s0 = pieces[0]
                if opener.endswith((',', '—', ':')):
                    s0_l = s0[0].lower() + s0[1:] if s0 and s0[0].isupper() else s0
                    first_part = f"{opener} {s0_l}"
                else:
                    first_part = f"{opener} {s0}"
                rest_parts = []
                for i, piece in enumerate(pieces[1:], 1):
                    conn = _SAM_CONNECTIVES[(i - 1) % len(_SAM_CONNECTIVES)]
                    pw = piece.split()
                    fw = pw[0] if pw else ""
                    is_acr = fw.isupper() and len(fw) <= 5
                    p = (piece[0].lower() + piece[1:]
                         if piece and piece[0].isupper() and not is_acr and len(fw) > 1
                         else piece)
                    rest_parts.append(conn.rstrip() + " " + p)
                text = first_part + "".join(rest_parts)

            return _safe_para(text.strip(), max_w)

        # ATOMIC EXCHANGE — the core fix ─
        def _exchange(alex_text: str, *sam_pools: List[str],
                      min_w: int = 40, max_w: int = 120,
                      opener_idx: int = 0) -> bool:
            """
            Build a complete Alex+Sam exchange atomically.
            Sam turn is built FIRST. Alex question only added if Sam has content.
            Returns True if exchange was added, False if skipped.
            """
            sam_text = _build_sam(*sam_pools, min_w=min_w, max_w=max_w, opener_idx=opener_idx)
            if not sam_text:
                return False  # skip entire exchange — no orphan Alex turn
            t = alex_text.strip()
            s = sam_text.strip()
            if t and len(t.split()) >= 4:
                segments.append({"speaker": "host1", "text": t, "emotion": "neutral"})
            if s and len(s.split()) >= 5:
                segments.append({"speaker": "host2", "text": s, "emotion": "neutral"})
            return True

        def _last_sam() -> str:
            return next(
                (s['text'] for s in reversed(segments) if s['speaker'] == 'host2'), ""
            )

        # PHASE 1 — HOOK
        hook_item = (next((x for x in stats if not _is_used(x)), None) or
                     next((x for x in facts if not _is_used(x)), None) or
                     next((x for x in longform if not _is_used(x)), None))

        if hook_item:
            hook_short = _safe_para(hook_item, 22)
            _mark(hook_item)
            hook_q = (f"What really grabbed me reading about {subject} was this detail: "
                      f"{hook_short} "
                      f"That kind of specificity immediately changes how you think about the whole picture.")
        else:
            hook_q = (f"What strikes me about {subject} is how many forces had to converge "
                      f"simultaneously — this wasn't the result of a single event or person. "
                      f"It was far more layered than most people realise.")

        _exchange(hook_q, defs, paras, facts, exs, min_w=50, max_w=110, opener_idx=0)

        # PHASES 2–8 — all use atomic _exchange()

        _exchange(_get_phase_q('what_is', subject, 0),
                  defs, facts, paras, exs, min_w=50, max_w=120, opener_idx=1)

        react3 = _alex_reaction_for_content(_last_sam(), 0)
        _exchange(f"{react3} {_get_phase_q('why_matters', subject, 0)}",
                  facts, stats, longform, paras, min_w=50, max_w=120, opener_idx=2)

        react4 = _alex_reaction_for_content(_last_sam(), 1)
        _exchange(f"{react4} {_get_phase_q('data', subject, 0)}",
                  stats, facts, longform, paras, min_w=50, max_w=130, opener_idx=3)

        react5 = _alex_reaction_for_content(_last_sam(), 2)
        _exchange(f"{react5} {_get_phase_q('examples', subject, 0)}",
                  exs, facts, longform, paras, min_w=50, max_w=120, opener_idx=4)

        react6 = _alex_reaction_for_content(_last_sam(), 3)
        _exchange(f"{react6} {_get_phase_q('surprising', subject, 0)}",
                  facts, stats, longform, paras, min_w=50, max_w=120, opener_idx=5)

        _exchange(_get_phase_q('challenges', subject, 0),
                  lims, facts, longform, paras, min_w=45, max_w=120, opener_idx=6)

        # Takeaway — guaranteed closing even if no conclusions extracted
        react8   = _alex_reaction_for_content(_last_sam(), 4)
        takeaway_q = _get_phase_q('takeaway', subject, 0)
        sam8 = _build_sam(concs, longform, facts, paras, min_w=50, max_w=120, opener_idx=7)
        if sam8:
            segments.append({"speaker": "host1", "text": f"{react8} {takeaway_q}", "emotion": "neutral"})
            segments.append({"speaker": "host2", "text": sam8, "emotion": "neutral"})
        else:
            segments.append({"speaker": "host1", "text": f"{react8} {takeaway_q}", "emotion": "neutral"})
            segments.append({"speaker": "host2",
                              "text": (f"Right, and the key insight is that {subject} is far more layered "
                                       f"than any single summary captures. When you keep the specific "
                                       f"details — the names, numbers, and tensions — in view together, "
                                       f"it stops being abstract and becomes a story with real stakes "
                                       f"and real consequences that echo beyond the page."),
                              "emotion": "neutral"})

        # EXPANSION LOOP — fill to target word count using remaining content
        target_floor = max(600, int(target_words * 0.85))
        q_idx = react_idx = 5
        opener_idx = 8

        while True:
            current_wc = sum(len(s['text'].split()) for s in segments)
            if current_wc >= target_floor and len(segments) >= 16:
                break
            remaining = [x for pool in [longform, facts, stats, exs, lims, sents, excerpt_sents]
                         for x in pool if not _is_used(x)]
            if not remaining:
                break
            prev_sam_text = _last_sam()
            reaction      = _alex_reaction_for_content(prev_sam_text, react_idx)
            question      = (_alex_q_for_content(prev_sam_text, q_idx)
                             if prev_sam_text else _alex_question(q_idx))
            added = _exchange(
                f"{reaction} {question}",
                longform, facts, stats, exs, sents, excerpt_sents,
                min_w=45, max_w=130, opener_idx=opener_idx,
            )
            if not added:
                break
            q_idx      = (q_idx + 1) % len(_ALEX_QUESTIONS)
            react_idx  = (react_idx + 1) % len(_ALEX_REACTIONS)
            opener_idx = (opener_idx + 1) % len(_SAM_TURN_OPENERS)

        # CLOSING EXCHANGE
        segments.append({
            "speaker": "host1",
            "text": (f"That's exactly the kind of depth I was hoping for. "
                     f"You've made {subject} feel like something that happened to real people "
                     f"— not just a chapter heading or a list of dates."),
            "emotion": "neutral",
        })
        segments.append({
            "speaker": "host2",
            "text": (f"That's exactly it. When you keep the specifics in view — "
                     f"the names, numbers, and tensions together — it stops being abstract "
                     f"and becomes a story worth understanding. The details are what make it real."),
            "emotion": "neutral",
        })

        # Apply safety net cleaner
        segments = _remove_consecutive_same_speaker(segments)

        title = topic_clean or content.get('title') or subject
        wc    = sum(len(s['text'].split()) for s in segments)
        return {
            "title":              title,
            "segments":           segments,
            "word_count":         wc,
            "estimated_duration": int((wc / 150) * 60),
        }

    
    # POLISH FALLBACK WITH LLM
    

    async def _polish_script(self, draft, fact_sheet, topic_excerpt,
                              topic_clean, keywords, target_words) -> Optional[Dict]:
        if not draft or not draft.get("segments"):
            return None
        subject    = topic_clean if topic_clean else draft.get("title", "this topic")
        draft_segs = draft.get("segments", [])
        raw_lines  = '\n'.join([
            f"{'Alex' if seg['speaker'] == 'host1' else 'Sam'}: {seg['text']}"
            for seg in draft_segs
        ])
        kw_line       = f"Focus keywords: {', '.join(keywords[:8])}" if keywords else ""
        draft_wc      = draft.get("word_count", 0)
        desired_words = min(int(target_words * 1.05), max(target_words, draft_wc))

        prompt = f"""Polish this podcast transcript to sound natural and engaging.
Subject: {subject}
{kw_line}

Source excerpt:
{topic_excerpt[:2000]}

Fact sheet:
{fact_sheet[:2000]}

Draft:
{raw_lines}

Rules:
- Target {int(desired_words*0.95)}–{int(desired_words*1.08)} words total.
- Sam turns: 40-80 words with specifics from source. Alex turns: 15-35 words, varied reactions.
- No greetings. Start mid-conversation.
- Output ONLY strictly alternating "Alex: ..." and "Sam: ..." lines.
- Never two consecutive same-speaker turns.
"""
        try:
            response = await self.llm.generate(
                prompt,
                system=(
                    "Polish dialogue. Only Alex/Sam lines, strictly alternating. "
                    "Stay grounded in excerpt — no new facts. "
                    "Sam turns 40-80 words with specifics. Alex varies reactions."
                ),
                options={**self._opts, 'temperature': 0.55,
                         'num_predict': min(3200, desired_words * 3)},
            )
        except Exception as e:
            print(f"  ⚠️  Polish step failed: {e}")
            return None

        if not response or len(response.strip()) < 80:
            return None
        parsed = self._parse_script(response.strip(), subject)
        parsed = self._enhance(parsed, topic_clean)
        if not self._validate(parsed):
            return None
        min_words = int(max(target_words * 0.85, draft_wc * 0.8, 140))
        min_segs  = max(4, int(len(draft_segs) * 0.7))
        if parsed['word_count'] < min_words or len(parsed.get('segments', [])) < min_segs:
            return None
        return parsed

    
    # SCRIPT PARSER
    

    def _parse_script(self, text: str, title: str) -> Dict:
        segments: List[Dict] = []
        cur_speaker: Optional[str] = None
        cur_lines:   List[str]     = []

        def flush():
            if cur_speaker and cur_lines:
                joined  = ' '.join(cur_lines).strip()
                cleaned = self._clean_dialogue(joined)
                if cleaned and len(cleaned.split()) >= 3:
                    segments.append({"speaker": cur_speaker,
                                     "text": cleaned, "emotion": "neutral"})

        for raw in text.split('\n'):
            line = raw.strip()
            if not line:
                continue
            m = re.match(
                r'^(Alex|Sam|Host\s?1|Host\s?2|A|S|H1|H2)\s*[:\-]\s*(.*)',
                line, re.IGNORECASE
            )
            if m:
                flush()
                cur_lines    = []
                raw_s        = m.group(1).strip().lower()
                content_part = m.group(2).strip()
                cur_speaker  = "host1" if raw_s in ('alex', 'host1', 'host 1', 'a', 'h1') \
                               else "host2"
                if content_part:
                    cur_lines = [content_part]
            elif cur_speaker:
                cur_lines.append(line)

        flush()

        segments = [
            s for s in segments
            if len(s['text'].split()) >= 4
            and not (s['text'].strip().endswith('?') and len(s['text'].split()) < 6)
        ]

        segments = _remove_consecutive_same_speaker(segments)
        segments = self._dedup_conceptual(segments)

        return {
            "title":      title,
            "segments":   segments,
            "word_count": sum(len(s['text'].split()) for s in segments),
        }

    def _clean_dialogue(self, text: str) -> str:
        text = re.sub(r'\*{1,3}(.*?)\*{1,3}', r'\1', text)
        text = re.sub(r'_{1,2}(.*?)_{1,2}', r'\1', text)
        text = re.sub(r'\[.*?\]',             '',    text)
        text = re.sub(r'\((?!.*\bsay\b).*?\)', '', text)
        text = re.sub(r'\s+', ' ', text).strip()
        return text

    def _validate(self, data: Dict) -> bool:
        if not data or 'segments' not in data:
            return False
        segs = data['segments']
        if len(segs) < 6:
            return False
        if len({s['speaker'] for s in segs}) < 2:
            return False
        if sum(len(s['text'].split()) for s in segs) < 100:
            return False
        q_ratio = sum(1 for s in segs if s['text'].strip().endswith('?')) / max(1, len(segs))
        if q_ratio > 0.35:
            return False
        noise  = sum(1 for s in segs if s['text'].endswith('?') and len(s['text'].split()) < 10)
        if noise > 3:
            return False
        filler = sum(1 for s in segs if not re.search(r'[A-Z][a-z]{2,}|\d', s['text']))
        if filler > len(segs) * 0.6:
            return False
        return True

    def _dedup_conceptual(self, segments: List[Dict]) -> List[Dict]:
        seen: Set[str] = set()
        result = []
        for seg in segments:
            key = re.sub(r'\s+', ' ', seg['text'][:80].lower().strip())
            if key not in seen:
                seen.add(key)
                result.append(seg)
        return result

    def _enhance(self, data: Dict, topic_clean: str = "") -> Dict:
        wc = sum(len(s['text'].split()) for s in data['segments'])
        data['word_count']         = wc
        data['estimated_duration'] = int((wc / 150) * 60)
        if topic_clean and not data.get('title'):
            data['title'] = topic_clean
        return data