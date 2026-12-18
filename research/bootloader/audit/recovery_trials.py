"""Offline-only audit using the checkout's PIC interpreters. Run from checkout root.
Temporary assembly is for size estimation and smoke tests only, never installation.
"""
from pathlib import Path
import json, subprocess, tempfile
from struct import pack
from openmaxfire.firmware import FirmwareImage, build_program_blocks, FirmwareImageError
from openmaxfire.preservation import compare_pic16f877a_dumps
from openmaxfire.pickit import serialize_intel_hex, _validate_complete_pickit_base
from tools.omf_images import stock_application, factory_application
from tools.omf_protocol import HELLO, BEGIN, BEGIN_PAYLOAD, frame, transfer, check_reply, verify_replies
from tools.pic14_emulator import PIC16F877A, parse_ihex
from tools.omf_sweep import Interpreter, Words
from tools import verify_omf_loader as lab
from stock_trials import get_file

def backup_checks():
    observed = {}
    demo = {0:0, 1:0, 0x400e:0x32,0x400f:0x3f,0x4200:0xff,0x4201:0}
    partial=FirmwareImage.parse(serialize_intel_hex(demo),filename='mock_PICkit.hex',variant='pickit')
    report=compare_pic16f877a_dumps([partial,partial])
    observed['same_partial_export_twice']={'words':len(partial.program_words),'eeprom':len(partial.eeprom_words),'user_ids':len(partial.user_id_words),'comparator_reports_authenticated':report.authenticated,'safe_to_continue':report.safe_to_continue}
    try:
        _validate_complete_pickit_base(partial)
        blocked=False
    except FirmwareImageError:
        blocked=True
    observed['complete_base_gate_rejected_partial']=blocked
    for version in ('2.02','2.06'):
        img=FirmwareImage.load(get_file(version,True))
        _validate_complete_pickit_base(img)
        old=dict(img.program_words)
        proposed=lab.expected_flash((stock_application if version=='2.02' else factory_application)(version))
        changes=[a for a in range(8192) if proposed[a]!=old[a]]
        assert all(0x1e80<=a<0x1e84 or 0x1e88<=a<0x2000 for a in changes)
        observed[version]={'differing_program_words_for_same_app':len(changes),
            'changed_validity_words':sum(a<0x1e84 for a in changes),
            'changed_resident_instructions':sum(a>=0x1e88 for a in changes),
            'changed_outside_loader':0, 'physical_reset_unchanged':True,
            'startup_unchanged':True, 'configuration':hex(img.configuration_word)}
    return observed

def interrupted_stock():
    cpu=PIC16F877A(parse_ihex(get_file('2.02',True).read_bytes()))
    old=cpu.words.copy()
    packets=build_program_blocks(FirmwareImage.load(get_file('2.06',False)))[:64]
    assert sum(len(b.data) for b in packets)==2048
    packet=b''.join(b.frame for b in packets)
    cpu.queue_uart(b'\xea'+packet)
    cpu.run(250000,until=lambda c:len(c.tx_bytes)==129)
    assert cpu.tx_bytes==bytes.fromhex('EB')+bytes.fromhex('E7 E4')*64
    read=PIC16F877A(parse_ihex(get_file('2.02',True).read_bytes()))
    read.words=cpu.words.copy()
    read.run(600000,until=lambda c:c.pc in (0x1800,0x1825))
    assert read.words!=old and read.pc==0x1800
    return {'case':'Original 2.02 after 64 corrected packets of 2.06, reboot without sender',
            'changed_words':sum(read.words[a]!=old[a] for a in old),
            'app_entry_after_interruption':hex(read.pc), 'rows_programmed':len(cpu.flash_writes)}

def status_probe(cpu):
    hello=frame(HELLO)
    answer={}
    app=stock_application('2.06')
    frames=list(transfer(app))
    image=lab.expected_flash(stock_application('2.02'))
    for label,saved in [('blank',lab.blank_flash()),('bootable',image)]:
        cpu.reset(saved)
        answer[label]=cpu.exchange(hello).hex()
    cpu.exchange(frames[1])
    answer['armed_before_write']=cpu.exchange(hello).hex()
    for command in frames[2:258]:cpu.exchange(command)
    answer['in_progress_1024_words']=cpu.exchange(hello).hex()
    partial=cpu.snapshot()
    cpu.reset(partial)
    assert cpu.run(steps=600000)==(0,b'')
    answer['reboot_after_1024_words']=cpu.exchange(hello).hex()
    for drop in (True,False):
        cpu.reset(image)
        trial=frames.copy()
        if drop:
            p=bytearray(trial[-1][4:12])
            p[2]^=1
            trial[-1]=frame(0x1e80,p)
        result,tx=cpu.run(b''.join(trial),4*len(trial))
        assert result==1
        label='failed_digest' if drop else 'after_success'
        answer[label+'_terminal_reply']=tx[-4:].hex()
        answer[label+'_poll']=cpu.exchange(hello).hex()
        assert tx[-3]==(0x18 if drop else 0x43)
    return answer

def study_source():
    # Change only temporary test input. No repo files or physical devices touched.
    src=lab.ASM.read_text()
    for block in ('write_row','verify_row'):
        before='        movf addrL,w\n        andlw 03\n        btfss STATUS,Z\n        goto '+block
        assert src.count(before)==1
        src=src.replace(before,'        btfsc FSR,3\n        goto '+block)
    src=src.replace('        incf FSR,f\n        btfsc FSR,3\n        goto verify_row','        incfsz FSR,f\n        btfsc FSR,3\n        goto verify_row')
    # Test ONLY a distinct recovery status. A shipping change needs protocol versioning.
    src=src.replace('identify:\n        movlw 49','identify:\n        movlw 49\n        btfss flags,0\n        movlw 52')
    # Reuse the manifest pointer setup to select the adjacent startup row.
    src=src.replace('        movlw 84\n        movwf addrL\n        movlw 1e\n        movwf addrH\nscan:', '        call manifest_addr\n        bsf addrL,2\nscan:')
    # Clear selector and shared counters before handoff, in bank zero.
    src=src.replace('        clrf PIR1\n        goto 1e84', '        clrf PIR1\n        clrf 2c\n        clrf 70\n        clrf 71\n        goto 1e84')
    return src

def scratch_candidate(cpu,tmp):
    src=study_source()
    original=lab.ASM,lab.HEX
    try:
        lab.ASM=tmp/'study.asm'
        lab.HEX=tmp/'study.hex'
        lab.ASM.write_text(src)
        subprocess.run(['gpasm','-q',str(lab.ASM)],cwd=tmp,check=True)
        size=lab.check_build()['resident_code_words']
        status=status_probe(cpu)
        assert status['failed_digest_poll']!=status['after_success_poll']
        for case in lab.CASES:
            app=lab.application(case)
            cpu.reset(lab.expected_flash(stock_application('2.02')))
            stream=list(transfer(app))
            code,output=cpu.run(b''.join(stream),4*len(stream))
            assert code==1 and cpu.snapshot()[:]==lab.expected_flash(app)
            verify_replies(output[i:i+4] for i in range(0,len(output),4))
            cpu.launches(case)
            cpu.reset(lab.expected_flash(app))
            cpu.launches(case)
        assert size==375
        case=('5215','2.71')
        cpu71=lab.new_cpu(lab.expected_flash(lab.application(case)),lab.synthetic_controller_eeprom(7))
        cpu71.run(4_000_000,until=lambda c:c.pc==0x1825)
        assert cpu71.pc==0x1825 and cpu71.ram[0x2C]==cpu71.ram[0x70]==cpu71.ram[0x71]==0
        cpu71.fast_forward_delays=True
        cpu71.run(250000,until=lambda c:c.pc==0x0300)
        assert cpu71.pc==0x0300
        return {'first_271_adc_control_after_selector':hex(cpu71.ram[0x1f]),'code_words':size,'metadata_and_trampoline':8,'free':376-size,'status':status,'nominal_targets_and_reboots':len(lab.CASES)}
    finally:
        lab.ASM,lab.HEX=original

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        tmp=Path(d)
        subprocess.run(['cc','-O3','-shared','-fPIC','-std=c99','tools/omf_fast.c','-o',str(tmp/'pic.so')],check=True)
        cpu=Interpreter(tmp/'pic.so')
        out={'backup':backup_checks(),'stock_cut':interrupted_stock(),'omf1_status':status_probe(cpu),
            'temporary_status_concept':scratch_candidate(cpu,tmp)}
        print(json.dumps(out,indent=2))
