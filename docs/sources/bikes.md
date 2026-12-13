# Bicycle pickup for a commute

Reviewed 2026-12-13. This workflow uses two historical versions of MobilityData's General Bikeshare Feed Specification (GBFS).

## Format evidence

| Source | Station data used here |
| --- | --- |
| [GBFS 2.3 release, 2022-04-05](https://github.com/MobilityData/gbfs/releases/tag/v2.3) and [2.3 station schema](https://raw.githubusercontent.com/MobilityData/gbfs-json-schema/master/v2.3/station_status.json) | The stock field is `num_bikes_available`. The feed's `last_updated` and each station's `last_reported` use integer Unix seconds. |
| [GBFS 3.0 release, 2024-04-11](https://github.com/MobilityData/gbfs/releases/tag/v3.0) and [3.0 station schema](https://raw.githubusercontent.com/MobilityData/gbfs-json-schema/master/v3.0/station_status.json) | The stock field becomes `num_vehicles_available`. Both timestamps become RFC 3339 strings. Fixtures include UTC with `Z` and signed offsets. |
| [2.3 station rules](https://github.com/MobilityData/gbfs/blob/v2.3/gbfs.md#station_statusjson) and [3.0 station rules](https://github.com/MobilityData/gbfs/blob/v3.0/gbfs.md#station_statusjson) | Both versions put stations under `data.stations`. A positive count can coexist with suspended rentals. `is_renting` governs pickup. `is_returning` and `num_docks_available` describe returns. |

## Local assumptions

Each invented network supplies a small `station_status.json` snapshot for a bicycle-only fleet. The request wraps snapshots in `feeds` and supplies a rider and an `as_of` clock in Unix seconds. Station numbers can recur across networks. The rider's pass selects exactly one network.

The assistant chooses the first installed station in walking order that allows rentals and meets the rider's minimum. The 45-second feed limit and 120-second station limit are personal rules. Both include the boundary. A cached feed can fail the first limit even when its individual reports satisfy the second.

These synthetic records and original programs require no live stations, downloads, route planning or bookings. Inputs assume valid whole-second timestamps and unique station IDs within each network. The fixture omits discovery, static station metadata, mixed vehicle types and full schema validation. Expected pickups are specified directly when constructing each trip.
