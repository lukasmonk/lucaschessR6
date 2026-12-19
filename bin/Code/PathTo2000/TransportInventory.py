from __future__ import annotations

from decimal import ROUND_FLOOR, Decimal


class TransportInventory:
    """Créditos de gasolina compartidos (los muestra el botón de gasolina) y pieza elegida.

    Los créditos se ganan en la gasolinera y se gastan al mover: cada movimiento
    descuenta el coste de la pieza seleccionada. No hay reparto por tipo de pieza.
    """

    TRANSPORTS = ("horse", "bishop", "rook")
    COSTS = {"horse": 3, "bishop": 4, "rook": 5}

    def __init__(self, credits=0, active="horse", fractional_credits=0):
        self.credits = max(0, int(credits or 0))
        fractional = max(Decimal(0), Decimal(str(fractional_credits or 0)))
        whole = int((fractional + Decimal("1e-12")).to_integral_value(rounding=ROUND_FLOOR))
        self.credits += whole
        self.fractional_credits = float(fractional - whole)
        if abs(self.fractional_credits) < 1e-12:
            self.fractional_credits = 0.0
        name = self._normalize_transport(active)
        # Un guardado antiguo puede traer transportes retirados (los peones):
        # se sustituye por el primero válido para que la ficha nunca quede inmóvil.
        self.active = name if name in self.TRANSPORTS else self.TRANSPORTS[0]

    def can_move(self, transport=None) -> bool:
        cost = self._cost(transport)
        return cost is not None and self.credits >= cost

    def consume(self, transport=None) -> bool:
        cost = self._cost(transport)
        if cost is None or self.credits < cost:
            return False
        self.credits -= cost
        return True

    def add_credits(self, credits) -> None:
        earned = max(Decimal(0), Decimal(str(credits or 0)))
        total = Decimal(str(self.fractional_credits)) + earned
        whole = int((total + Decimal("1e-12")).to_integral_value(rounding=ROUND_FLOOR))
        self.credits += whole
        self.fractional_credits = float(total - whole)
        if abs(self.fractional_credits) < 1e-12:
            self.fractional_credits = 0.0

    def set_active(self, transport) -> None:
        name = self._normalize_transport(transport)
        if name not in self.TRANSPORTS:
            raise ValueError("invalid transport")
        self.active = name

    def _cost(self, transport) -> int | None:
        name = self._normalize_transport(transport)
        if name not in self.COSTS:
            return None
        return int(self.COSTS[name])

    def _normalize_transport(self, transport) -> str:
        if transport is None:
            return self.active
        return str(transport).lower()

    def to_dict(self) -> dict:
        return {
            "credits": self.credits,
            "fractional_credits": self.fractional_credits,
            "active": self.active,
        }

    @classmethod
    def from_dict(cls, data) -> TransportInventory:
        data = data or {}
        if "credits" in data:
            credits = int(data.get("credits") or 0)
        else:
            # Guardado antiguo con recuento por tipo de pieza: se migra al total.
            legacy = data.get("inventory")
            credits = sum(int(value or 0) for value in legacy.values()) if isinstance(legacy, dict) else 0
        return cls(
            credits=credits,
            active=data.get("active", "horse"),
            fractional_credits=data.get("fractional_credits", 0),
        )
