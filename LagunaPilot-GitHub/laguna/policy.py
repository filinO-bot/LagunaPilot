# SPDX-License-Identifier: GPL-3.0-only
"""Policy applies only to hypothetical analysis. Live shell planning is in rescue.py."""
from dataclasses import dataclass

def consumable_allowed(*,round_rewards_complete,mode,ordinary_safe,saves_remaining_rewards,available):
    return (round_rewards_complete is False and mode=='round_rewards' and ordinary_safe is False
            and saves_remaining_rewards is True and type(available) is int and available>0)

@dataclass
class ResourcePolicy:
    locked:bool=False
    revision:int=0
    def observe(self,mode,complete):
        self.revision+=1
        if complete is True or mode=='total':
            self.locked=True
    def recommend(self,*,verified=False,confirmed=False,expanded=False,revision=None,**kwargs):
        return (not self.locked and revision==self.revision and verified is True and confirmed is True
                and expanded is True and consumable_allowed(**kwargs))

