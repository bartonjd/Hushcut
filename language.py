"""Language profiles and local, explainable prompts for uncertain meanings."""
from dataclasses import dataclass
from audio_engine import tokens

LEVELS = ('Full list','Balanced','Strong only')
MILD = frozenset('ass hell damn damned dammit crap jerkoff'.split()) | {'damn it'}
MODERATE = frozenset('asshole assholes bastard bastards bitch bitches bitching dick dickhead douchebag piss pissed prick slut tit tits twat wanker whore'.split()) | {'dumb ass','dumbass','goddammit','goddamn','god damn','son of a bitch','wtf'}

def key(text):
    return ' '.join(tokens(text))

def lines(text):
    return {key(s):s.strip() for s in text.splitlines() if key(s)}

@dataclass(frozen=True)
class Policy:
    listed: str
    custom: str
    active: bool = True
    level: str = LEVELS[0]
    allow: str = ''
    ask: str = ''
    context: bool = True
    mild: frozenset = MILD
    moderate: frozenset = MODERATE

    def tier(self,term):
        return 'mild' if term in self.mild else 'moderate' if term in self.moderate else 'strong'

    def groups(self):
        result = {name:[] for name in ('mild','moderate','strong')}
        for term,display in lines(self.listed).items():
            result[self.tier(term)].append(display)
        return result

    def filtered(self):
        if not self.active:
            return {}
        exclude = set(lines(self.allow))
        if self.level in LEVELS[1:]:
            exclude.update(self.mild)
        if self.level==LEVELS[2]:
            exclude.update(self.moderate)
        return {k:v for k,v in lines(self.listed).items() if k not in exclude}

    def entries(self):
        # Custom entries are explicit even with the profanity filter switched off.
        return '\n'.join((self.filtered() | lines(self.custom)).values())

    def classify(self,hits,words,index):
        filtered = self.filtered()
        ask = lines(self.ask) if self.active else {}
        custom = lines(self.custom)
        for h in hits:
            term = key(h.label)
            h.category = 'custom' if term in custom else self.tier(term)
            if term not in filtered:
                continue
            if term in ask:
                h.reason = 'You chose to review every use of this term.'
            elif self.context:
                h.reason = meaning(term,h.source,words,index)
            if h.reason:
                h.enabled = False

def meaning(term,source,words,index):
    if not source:
        return ''
    start,end = source
    # Do not borrow clues across a long pause or a sentence boundary.
    nearby = set()
    for pos,direction in ((start,-1),(end,1)):
        for _ in range(7):
            nxt = pos+direction
            if not 0<=nxt<len(index):
                break
            a,b = sorted((index[pos][1],index[nxt][1]))
            if a!=b and (words[b][1]-words[a][2]>1.5 or
                         words[a][0].rstrip('”"’').endswith(('.','!','?'))):
                break
            nearby.add(index[nxt][0])
            pos = nxt
    if term in ('bastard','bastards'):
        if nearby.intersection(('born','marriage','child','children','heir','throne','king','son',
                                'daughter','father','mother','lineage','inheritance','wedlock')):
            return 'Possible reference to parentage or inheritance. Listen before editing.'
        return 'Could refer to parentage or be an insult. Check the passage.'
    if term=='ass' and nearby.intersection(('donkey','mule','cart','saddle','riding','rode','ox','beast','foal','burden')):
        return 'This may refer to an animal.'
    if term in ('bitch','bitches') and nearby.intersection(('dog','dogs','puppy','puppies','kennel','litter','breed','hound','breeding')):
        return 'Possible reference to a female dog.'
    if term=='hell' and nearby.intersection(('heaven','afterlife','souls','eternal','devil','angels','purgatory','hades')):
        return 'Possible reference to the afterlife.'
    if term=='dick' and (nearby.intersection(('said','asked','replied','moby','richard','called','told','named','mr','uncle'))
                         or words[index[start][1]][0].strip().startswith('Dick')):
        return 'This could be a name.'
    if term=='prick' and nearby.intersection(('needle','pin','thorn','finger','spindle','blood','skin')):
        return 'This might describe a physical sensation.'
    if term in ('tit','tits') and nearby.intersection(('bird','birds','blue','crested','willow','flock','feeder','nest')):
        return 'Possible bird name.'
    return ''
