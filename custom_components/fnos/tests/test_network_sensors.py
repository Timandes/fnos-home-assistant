"""Exercise network sensor setup and values without Home Assistant installed."""

import __future__
import ast
import logging
from pathlib import Path
from types import SimpleNamespace
import unittest


SENSOR_PATH = Path(__file__).resolve().parents[1] / "sensor.py"
MISSING_NETWORK_DATA = (
    {},
    {"net": None},
    {"net": {}},
    {"net": {"ifs": None}},
    {"net": {"ifs": []}},
)


class CoordinatorEntityStub:
    """Provide only the coordinator binding needed by the sensor class."""

    def __class_getitem__(cls, unused_item):
        return cls

    def __init__(self, coordinator):
        self.coordinator = coordinator


class SensorEntityStub:
    """Stand in for Home Assistant's sensor base class."""


def load_sensor_namespace():
    """Compile production network descriptions, setup and entity bodies."""
    tree = ast.parse(SENSOR_PATH.read_text(encoding="utf-8"))
    nodes = [
        node for node in tree.body
        if (
            isinstance(node, (ast.ClassDef, ast.AsyncFunctionDef))
            and node.name in {"async_setup_entry", "FnosNetworkIfsSensorEntity"}
        ) or (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "NETWORK_IFS_SENSORS"
        )
    ]
    namespace = {
        "CoordinatorEntity": CoordinatorEntityStub,
        "FnosSystemCoordinator": SimpleNamespace,
        "SensorEntity": SensorEntityStub,
        "DeviceInfo": dict,
        "DOMAIN": "fnos",
        "CONF_DISKS": "disks",
        "CONF_VOLUMES": "volumes",
        "CONF_NETWORK_IFS": "network_ifs",
        "_LOGGER": logging.getLogger(__name__),
        "FnosSensorEntity": lambda *args: ("system", args),
        "UTILISATION_SENSORS": [SimpleNamespace(key="cpu_total_load")],
        "INFORMATION_SENSORS": [],
        "HWSENSORS": [],
        "FnosSensorEntityDescription": SimpleNamespace,
        "SensorDeviceClass": SimpleNamespace(DATA_RATE="data_rate"),
        "SensorStateClass": SimpleNamespace(MEASUREMENT="measurement"),
        "UnitOfDataRate": SimpleNamespace(
            BYTES_PER_SECOND="B/s", KILOBYTES_PER_SECOND="kB/s"
        ),
    }
    module = ast.Module(body=nodes, type_ignores=[])
    # Postpone HA-only type annotations while executing the production bodies.
    code = compile(
        module, str(SENSOR_PATH), "exec",
        flags=__future__.annotations.compiler_flag,
    )
    exec(code, namespace)  # pylint: disable=exec-used
    return namespace


def make_coordinator(data):
    """Build the coordinator attributes used by the production entity."""
    return SimpleNamespace(
        data=data,
        machine_id="test-nas",
        host_name_data={"hostName": "NAS", "trimVersion": "1.0"},
        last_update_success=True,
    )


class NetworkSensorValueTests(unittest.TestCase):
    """Cover missing samples, interface matching, zero rates and recovery."""

    def setUp(self):
        self.namespace = load_sensor_namespace()

    def test_missing_network_samples_return_unknown(self):
        for data in MISSING_NETWORK_DATA:
            for description in self.namespace["NETWORK_IFS_SENSORS"]:
                with self.subTest(data=data, key=description.key):
                    entity = self.namespace["FnosNetworkIfsSensorEntity"](
                        make_coordinator(data), description, {"name": "eth0"}
                    )
                    self.assertIsNone(entity.native_value)

    def test_interface_matching_missing_interface_and_recovery(self):
        coordinator = make_coordinator({})
        for description, field in zip(
            self.namespace["NETWORK_IFS_SENSORS"], ("transmit", "receive")
        ):
            entity = self.namespace["FnosNetworkIfsSensorEntity"](
                coordinator, description, {"name": "eth0"}
            )
            unique_id = entity._attr_unique_id  # pylint: disable=protected-access
            for sample, expected in (
                ({"ifs": [{"name": "eth1", field: 999},
                          {"name": "eth0", field: 42}]}, 42),
                (None, None),
                ({"ifs": None}, None),
                ({"ifs": [{"name": "eth1", field: 999}]}, None),
                ({"ifs": [{"name": "eth0", field: 0}]}, 0),
            ):
                with self.subTest(key=description.key, sample=sample):
                    coordinator.data = {"net": sample}
                    self.assertEqual(entity.native_value, expected)
                    self.assertEqual(
                        entity._attr_unique_id,  # pylint: disable=protected-access
                        unique_id,
                    )


class NetworkSensorSetupTests(unittest.IsolatedAsyncioTestCase):
    """Verify a missing network response cannot abort the sensor platform."""

    async def test_setup_with_missing_network_still_adds_system_sensors(self):
        for data in MISSING_NETWORK_DATA:
            with self.subTest(data=data):
                entities = await self.setup_sensors(data)
                self.assertEqual(len(entities), 1)
                self.assertEqual(entities[0][0], "system")

    async def test_setup_adds_both_directions_for_each_interface(self):
        entities = await self.setup_sensors(
            {"net": {"ifs": [{"name": "eth0"}, {"name": "eth1"}]}}
        )
        self.assertEqual(len(entities), 5)
        self.assertEqual(
            [entity.ifs_name for entity in entities[1:]],
            ["eth0", "eth0", "eth1", "eth1"],
        )

    async def test_setup_respects_configured_interfaces(self):
        entities = await self.setup_sensors(
            {"net": {"ifs": [{"name": "eth0"}, {"name": "eth1"}]}},
            {"network_ifs": [{"name": "eth1"}]},
        )
        self.assertEqual(len(entities), 3)
        self.assertTrue(
            all(entity.ifs_name == "eth1" for entity in entities[1:])
        )

    async def setup_sensors(self, system_data, entry_data=None):
        """Run production platform setup and capture the registered entities."""
        namespace = load_sensor_namespace()
        entry = SimpleNamespace(
            title="NAS",
            data=entry_data or {},
            runtime_data=SimpleNamespace(
                coordinator=make_coordinator(system_data),
                disk_coordinator=make_coordinator({"store": {"array": []}}),
            ),
        )
        entities = []
        await namespace["async_setup_entry"](None, entry, entities.extend)
        return entities


if __name__ == "__main__":
    unittest.main()
