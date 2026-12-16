"""wattwatch: smart energy monitoring with simulated sensor data.

Safety: this project works with **simulated** readings and low-voltage
isolation ideas only.  Never connect a microcontroller directly to
mains voltage; real metering needs certified isolated hardware
(CT clamps, isolated ADC front-ends) installed by qualified people.

Quick start::

    from wattwatch import HouseholdSimulator, EnergyStore

    store = EnergyStore(":memory:")
    readings = HouseholdSimulator(seed=2077).generate(1_700_000_000.0, 1440, 60.0)
    store.add_many(readings)
    print(store.stats())
"""
from .core import Reading, detect_anomalies, integrate_energy_kwh
from .mqtt_iface import MqttPublisher
from .simulator import HouseholdSimulator
from .storage import EnergyStore

__version__ = "0.1.0"

__all__ = [
    "Reading",
    "integrate_energy_kwh",
    "detect_anomalies",
    "HouseholdSimulator",
    "EnergyStore",
    "MqttPublisher",
    "__version__",
]
