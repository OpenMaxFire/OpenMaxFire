"""Exhaustive offline single-setting check for the four supported profiles.

From the OpenMaxFire root run
    PYTHONPATH=src python3 -B -m tools.verify_settings_fields
The reference below hardcodes layout, bounds, encoding and checksum rules
independently of the runtime schema and codecs. No serial transport is used.
"""
from collections import Counter
from openmaxfire.configuration import ConfigurationImage, configuration_schema, plan_configuration_update
from openmaxfire.profiles import PROFILES_BY_KEY
from openmaxfire.simulator import default_eeprom


def check(ok, details):
    if not ok:
        raise AssertionError(details)


def seal(raw):
    # Add modulo 65536 and rotate one place left at every step.
    end = {4: 0x69, 5: 0x9A, 7: 0xFF}[raw[2]]
    word = 0
    for byte in raw[2:end + 1]:
        word = (word + byte) % 65536
        high_bit, low_bits = divmod(word, 32768)
        word = low_bits * 2 + high_bit
    return word.to_bytes(2, 'big') + bytes(raw[2:])


def layout(fmt):
    """Yield name, absolute address, legal values and bit mask."""
    for bank, start in zip('ab', (0x30, 0x4D) if fmt == 4 else (0x40, 0x70)):
        prefix = f'fuel_{bank}.'
        for group, name in enumerate(('fan', 'feed', 'ash_increment')):
            for index in range(8):
                yield prefix + name + '.level_' + str(index + 1), start + group * 8 + index, range(256), 0
        if fmt == 4:
            for offset, name in enumerate(('startup_fan', 'startup_feed', 'ash_dump_fan',
                                            'ash_dump_feed', 'startup_time_percent'), 24):
                yield prefix + name, start + offset, range(256), 0
            continue
        for offset, name, domain in (
            (0x18, 'startup_fan', range(256)),
            (0x19, 'startup_feed', range(256)),
            (0x1A, 'startup_time_percent', range(256)),
            (0x1B, 'igniter_time_percent', range(256)),
            (0x20, 'ash_dump_fan', range(256)),
            (0x21, 'ash_dump_feed', range(256)),
            (0x22, 'ash_dump_time_percent', range(256)),
            (0x23, 'ash_dump_heat_level', range(9)),
            (0x24, 'ash_dump_target_percent', range(101)),
            (0x28, 'convection_tc_25_percent', range(131)),
            (0x29, 'convection_tc_100_percent', range(40, 256)),
        ):
            yield prefix + name, start + offset, domain, 0
        if fmt == 7:
            yield prefix + 'thermostat_heat_level', start + 0x2A, range(9), 0
            yield prefix + 'lean_burn_threshold_percent', start + 0x2B, range(101), 0
            yield prefix + 'lean_burn_fan_percent', start + 0x2C, range(-30, 31), 0
            yield prefix + 'lean_burn_feed_percent', start + 0x2D, range(-30, 31), 0
            yield prefix + 'ratio_ash_trimpot_mode', start + 0x2E, (False, True), 1
            yield prefix + 'disable_auto_restart', start + 0x2E, (False, True), 2


def encode(name, value, mask, previous):
    if mask:
        return previous & ~mask | mask * int(value)
    if name.endswith('lean_burn_threshold_percent'):
        return value * 128 // 100
    if name.endswith(('lean_burn_fan_percent', 'lean_burn_feed_percent')):
        sign = (value > 0) - (value < 0)
        if name.endswith('feed_percent'):
            sign = -sign
        return 128 + sign * (abs(value) * 128 // 100 + 1)
    return value


def sweep(profile):
    fmt = profile.data_format
    raw = bytearray(default_eeprom(profile))
    check(raw == seal(raw), 'bad default checksum')
    if fmt != 4:
        for low in (0x68, 0x98):
            raw[low:low + 2] = bytes((0, 255))
    baseline = seal(raw)
    specs = list(layout(fmt))
    schema = configuration_schema(fmt)
    writable = {field.name: (field.address, field.mask) for field in schema.fields if field.writable}
    check(writable == {name: (addr, mask) for name, addr, _, mask in specs}, 'schema differs')
    counts = Counter(fields=len(specs))
    for name, address, domain, mask in specs:
        # Every starting byte for flags checks preservation of the other seven bits.
        for initial in range(256) if mask else (baseline[address],):
            raw = bytearray(baseline)
            raw[address] = initial
            before = seal(raw)
            source = ConfigurationImage(before, profile.key)
            label = 'flag_extra' if mask and initial != baseline[address] else 'allowed'
            for value in domain:
                context = (profile.key, name, value, hex(initial))
                expected = bytearray(before)
                expected[address] = encode(name, value, mask, initial)
                expected = seal(expected)
                try:
                    plan = plan_configuration_update(source, {name: value}, profile)
                except ValueError as exc:
                    if expected[:2] == bytes(2) and 'zero' in str(exc):
                        counts['zero_blocked'] += 1
                        continue
                    raise AssertionError(context) from exc
                target = plan.target
                check(source.raw == before, ('source mutated', context))
                check(target.raw == expected, ('incorrect raw bytes or checksum', context))
                check(target.source_profile_key == profile.key, ('changed profile', context))
                check(expected[:2] != bytes(2), ('zero accepted', context))
                decoded = schema.by_name[name].decode(target.raw)
                check(type(decoded) is type(value) and decoded == value, ('round trip', context, decoded))
                changed = [i for i, pair in enumerate(zip(before, expected)) if pair[0] != pair[1]]
                check([c.address for c in plan.changes] == changed, ('diff', context))
                operations = [(op.unit, op.address, op.value) for op in plan.operations]
                expected_ops = [('A', address, expected[address]), ('C', 1, 0)] if changed else []
                check(operations == expected_ops, ('plan', context, operations))
                counts[label] += 1
                counts['changed' if changed else 'no_op'] += 1
            if label == 'allowed':
                # Invalid boundaries plus every excluded byte for TC and ash targets.
                invalid = (0, 1, None) if mask else [domain.start - 1, domain.stop, True, '1']
                if name.endswith(('convection_tc_25_percent', 'convection_tc_100_percent',
                                  'ash_dump_target_percent')):
                    invalid = [v for v in range(256) if v not in domain] + [-1, 256, True, '1']
                for value in invalid:
                    try:
                        plan_configuration_update(source, {name: value}, profile)
                    except (ValueError, TypeError):
                        counts['invalid_blocked'] += 1
                    else:
                        raise AssertionError(('invalid edit accepted', profile.key, name, value))
    return counts


def main():
    print('Offline single-field plans on default_eeprom. TC pair baseline 0/255 in formats 05 and 07.')
    print('Legal domain sweep covers each writable field in both banks, including booleans.')
    print('Extra flag cases vary all other initial byte patterns. Invalid checks use separate counts.')
    print('Exact 256-byte images compared with an independent encoding and raw checksum.')
    print('Also checked source preservation, display round trips, diff addresses and offline operation order.')
    print('No serial I/O. No conclusion about operating safety or physical writes.')
    headers = ('fields', 'allowed', 'flag_extra', 'changed', 'no_op', 'zero_blocked', 'invalid_blocked')
    def row(key, counts):
        print(f'{key:16}', *(f'{counts[h]:>{len(h)+2}}' for h in headers), flush=True)
    print(f'{"profile":16}', *(f'{h:>{len(h)+2}}' for h in headers))
    total = Counter()
    for key in ('fw202-format04', 'fw206-format05', 'fw270-format07', 'fw271-format07'):
        counts = sweep(PROFILES_BY_KEY[key])
        row(key, counts)
        total.update(counts)
    row('TOTAL', total)
    print('PASS. Accepted plans checked:', total['allowed'] + total['flag_extra'])


if __name__ == '__main__':
    main()
