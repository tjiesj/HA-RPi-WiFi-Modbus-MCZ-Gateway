"""Beslissingen zonder I/O. Elke aanroep levert nul of één voorstel."""
import math
from .settings import PROTOCOL


def number(x,lo,hi):
    try:
        n=float(x)
        if math.isfinite(n) and lo<=n<=hi:
            return n
    except (ValueError,TypeError):
        pass
    return None


def target(strategy,f,d,step,h,lo,hi):
    if strategy=='Proportioneel':
        a=1+int((d+1e-8)//step) if d>=0 else 1
        if a<f and d>(f-1)*step-h+1e-8:
            a=f
    else:
        a=f+(1 if d>h else -1 if d<=-h else 0)
    return min(hi,max(lo,a))


def move(f,a):
    return f+(a>f)-(a<f)


class Controller:
    def __init__(self):
        self.began=None
        self.last_good=None
        self.valid_count=0
        self.bad_since=None
        self.session=None
        self.last_nonce=None
        self.pending=None
        self.last_block='Geen'
        self.block_time=0
        self.sims={}
        self.last_sim=0
        self.held=None
        self.previous_reason=None

    def reset(self):
        self.session=None
        self.pending=None

    def evaluate(self,t,g,p):
        if self.began is None:
            self.began=t
        f=g.get('flame',0)
        if type(f)!=int or not 1<=f<=5:
            f=0
        enabled=p['enabled']
        mode=p['mode']
        auto=mode=='AUTO'
        strategy=p['strategy']
        x=number(p['room'],5,35)
        y=number(p['goal'],15,25)
        age=p['age']
        limit=p['timeout']
        good=x is not None and 0<=age<limit
        if good:
            self.valid_count+=1
            if self.bad_since is None or self.valid_count>=2:
                self.bad_since=None
            self.last_good=t-age
        else:
            self.valid_count=0
            if self.bad_since is None:
                self.bad_since=min(t,self.last_good if self.last_good is not None else t,
                                   t-age if age>=0 else t)
        valid=good and self.bad_since is None
        expired=self.bad_since is not None and t-self.bad_since>=limit
        d=round(y-x,3) if valid and y is not None else None
        lo,hi=p['low'],p['high']
        cfg=(mode in ('AUTO','MAN') and strategy in ('Proportioneel','Incrementeel')
             and 1<=lo<=hi<=5 and 0<=p['hyst']<p['step'] and 0.1<=p['step']<=2
             and 60<=p['up']<=900 and 60<=p['down']<=900 and 60<=limit<=900
             and 1<=p['manual']<=5 and y is not None)
        def calc(which,start):
            return target(which,start,d,p['step'],p['hyst'],lo,hi)
        a=0
        if cfg and f:
            if not auto:
                a=max(lo,min(hi,p['manual']))
            elif valid:
                a=calc(strategy,f)
        nxt=move(f,a) if a and f else 0
        delay=p['up'] if a>f else p['down']
        left=max(0,int(g.get('cooldown',0)))
        if g.get('last'):
            left=max(left,math.ceil(delay-(t-g['last'])))
        if a==f or not a:
            left=0
        connected=(p['gateway'] in ('Monitor','Proef','Stopproef','Bediening') and g.get('version')==PROTOCOL
                   and -2<=t-g.get('stamp',0)<=12 and bool(g.get('nonce')))
        live=connected and g.get('active') is True and p['gateway'] in ('Proef','Bediening')
        fatal=''
        reason=''
        command=None
        if not connected:
            fatal='Gateway offline, verkeerde versie of bericht ouder dan 12 s'
        elif not live or g.get('fault'):
            fatal=g.get('fault') or 'Alleen monitor: lokale vrijgave ontbreekt'
        elif not cfg or not f:
            fatal='Ongeldige instellingen of vlamstand'
        elif self.session and self.session!=g.get('session'):
            fatal='Nieuwe Pi-sessie'
        elif auto and expired:
            fatal='Temperatuursensor time-out'
        if not enabled:
            self.reset()
        if self.pending and g.get('confirmed')==self.pending[0]:
            self.pending=None
        if self.pending and t-self.pending[1]>=15:
            fatal='Opdracht niet bevestigd, controleer paneel'
        if self.held and enabled:
            fatal=self.held
        if not enabled:
            self.held=None
        if not connected or g.get('fault'):
            reason=fatal
        elif not enabled:
            reason='Regeling uitgeschakeld'
        elif fatal:
            reason=fatal
        elif self.pending:
            reason='Wachten op dubbele teruglezing'
        elif auto and not valid:
            reason='Temperatuur herstellen: wacht op tweede controle' if good else 'Temperatuur tijdelijk onbeschikbaar'
        elif not g.get('ready'):
            reason=g.get('reason') or 'Geen vrijgave'
        elif f==a:
            reason='Stand behouden'
        elif left:
            reason='Wachttijd actief'
        elif self.last_nonce==g.get('nonce') or t-g['stamp']>=5:
            reason='Wachten op nieuw meetbericht'
        else:
            reason='Gereed voor bijsturing'
            command=dict(v=PROTOCOL,nonce=g['nonce'],session=g['session'],to=nxt,ts=int(t),
                         wait=delay,**{'from':f})
            self.last_nonce=g['nonce']
            self.pending=(g['nonce'],t)
        if enabled and fatal:
            self.held=fatal
        elif enabled:
            self.session=g.get('session')
        if reason!=self.previous_reason and reason not in ('Stand behouden','Gereed voor bijsturing',
                'Regeling uitgeschakeld','Wachten op dubbele teruglezing','Wachttijd actief'):
            self.last_block=reason
            self.block_time=int(t)
        self.previous_reason=reason
        # Schaduwregelaars met eigen klok en stand, nooit een publicatie.
        running=(connected and f and g.get('status')=='IN WERKING')
        if not running:
            self.sims.clear()
        if running and valid and cfg:
            for name in ('Proportioneel','Incrementeel'):
                vf,last=self.sims.get(name,(f,t))
                va=calc(name,vf)
                if g.get('ready') and va!=vf and t-last>=(p['up'] if va>vf else p['down']):
                    vf,last=move(vf,va),t
                self.sims[name]=(vf,last)
        return dict(reason=reason,disable=bool(enabled and fatal),command=command,advice=a,
            next=nxt,wait=left,delta=d,block=self.last_block,block_time=self.block_time,
            prop=self.sims.get('Proportioneel',(None,))[0],
            inc=self.sims.get('Incrementeel',(None,))[0])
