"""Standardized immutable AD state representation for multi-dimensional modeling."""
from dataclasses import dataclass, field
from typing import Iterator


@dataclass(frozen=True)
class ADState:
    controlled_principals: frozenset[str] = field(default_factory=frozenset)
    added_memberships: frozenset[tuple[str, str]] = field(default_factory=frozenset)
    obtained_tickets: frozenset[str] = field(default_factory=frozenset)
    remaining_steps: int = 100

    @property
    def controlled_nodes(self) -> frozenset[str]:
        """Compatibility alias returning directly controlled principals."""
        return self.controlled_principals

    def __iter__(self) -> Iterator[str]:
        """Deterministic iterator yielding formatted state tokens for legacy compatibility."""
        yield from sorted(self.controlled_principals)
        for u, g in sorted(self.added_memberships):
            yield f"member:{u}:{g}"
        for t in sorted(self.obtained_tickets):
            yield f"ticket:{t}"

    def __contains__(self, item: object) -> bool:
        if isinstance(item, str):
            if item in self.controlled_principals or item in self.obtained_tickets:
                return True
            for u, g in self.added_memberships:
                if item == f"member:{u}:{g}":
                    return True
        elif isinstance(item, tuple) and len(item) == 2:
            return item in self.added_memberships
        return False

    def __len__(self) -> int:
        return len(self.controlled_principals) + len(self.added_memberships) + len(self.obtained_tickets)

    def to_canonical(self) -> dict:
        """Stable, deterministic serialization dictionary with state_schema_version."""
        return {
            'state_schema_version': 1,
            'controlled_principals': sorted(self.controlled_principals),
            'added_memberships': sorted(self.added_memberships),
            'obtained_tickets': sorted(self.obtained_tickets),
            'remaining_steps': self.remaining_steps,
        }

    def canonical_sort_key(self) -> tuple:
        """Tuple key for deterministic sorting in Q-table."""
        return (
            self.remaining_steps,
            tuple(sorted(self.controlled_principals)),
            tuple(sorted(self.added_memberships)),
            tuple(sorted(self.obtained_tickets)),
        )

    @classmethod
    def from_canonical(cls, record: dict) -> 'ADState':
        if not isinstance(record, dict):
            raise ValueError("ADState record must be a dict")
        if type(record.get('state_schema_version')) is not int or record['state_schema_version'] != 1:
            raise ValueError("Invalid or missing state_schema_version; expected 1")
        if 'controlled_principals' not in record or not isinstance(record['controlled_principals'], list):
            raise ValueError("Invalid or missing controlled_principals")
        if 'added_memberships' not in record or not isinstance(record['added_memberships'], list):
            raise ValueError("Invalid or missing added_memberships")
        if 'obtained_tickets' not in record or not isinstance(record['obtained_tickets'], list):
            raise ValueError("Invalid or missing obtained_tickets")
        if 'remaining_steps' not in record:
            raise ValueError("Missing remaining_steps in ADState record")
        if type(record['remaining_steps']) is not int or record['remaining_steps'] < 0:
            raise ValueError("remaining_steps must be a non-negative integer")

        memberships = []
        for item in record['added_memberships']:
            if not isinstance(item, (list, tuple)) or len(item) != 2 or any(not isinstance(v, str) or not v for v in item):
                raise ValueError(f"Invalid added_membership pair: {item}")
            memberships.append((item[0], item[1]))

        for p in record['controlled_principals']:
            if not isinstance(p, str) or not p:
                raise ValueError(f"Invalid controlled_principal: {p}")
        for t in record['obtained_tickets']:
            if not isinstance(t, str) or not t:
                raise ValueError(f"Invalid obtained_ticket: {t}")

        for field, values in [('controlled_principals', record['controlled_principals']),
                              ('obtained_tickets', record['obtained_tickets']),
                              ('added_memberships', memberships)]:
            if len(values) != len(set(values)):
                raise ValueError(f'duplicate {field}')

        return cls(
            controlled_principals=frozenset(record['controlled_principals']),
            added_memberships=frozenset(memberships),
            obtained_tickets=frozenset(record['obtained_tickets']),
            remaining_steps=record['remaining_steps'],
        )

    @classmethod
    def from_tokens(cls, tokens, remaining_steps: int = None) -> 'ADState':
        if remaining_steps is None or type(remaining_steps) is not int or remaining_steps < 0:
            raise ValueError("Cannot reconstruct ADState from tokens without non-negative integer remaining_steps")
        controlled = []
        memberships = []
        tickets = []
        for tok in tokens:
            if tok.startswith('member:'):
                parts = tok.split(':', 2)
                if len(parts) == 3:
                    memberships.append((parts[1], parts[2]))
            elif tok.startswith('ticket:'):
                parts = tok.split(':', 1)
                if len(parts) == 2:
                    tickets.append(parts[1])
            else:
                controlled.append(tok)
        return cls(
            controlled_principals=frozenset(controlled),
            added_memberships=frozenset(memberships),
            obtained_tickets=frozenset(tickets),
            remaining_steps=remaining_steps,
        )

