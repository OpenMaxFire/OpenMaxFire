; OMF-BL v1.1 | PIC16F877A, 10 MHz | emulator prototype
; No configuration, ID, EEPROM, application, or manifest records in this file.
; Reset stub stays at 0000. The interrupt vector at 0004 belongs to the app.
; 1E80..83 is the validity row. 1E84..87 holds the application reset row.
; Only 1E88..1FFF is executable loader code. Every call is on page 3.
        list p=16f877a, r=hex
        errorlevel -302
INDF    equ 00
STATUS  equ 03
FSR     equ 04
PCLATH  equ 0a
INTCON  equ 0b
PIR1    equ 0c
TMR1L   equ 0e
TMR1H   equ 0f
T1CON   equ 10
RCSTA   equ 18
TXREG   equ 19
RCREG   equ 1a
TRISC   equ 07              ; bank 1
TXSTA   equ 18
SPBRG   equ 19
EEDATA  equ 0c              ; bank 2
EEADR   equ 0d
EEDATH  equ 0e
EEADRH  equ 0f
EECON1  equ 0c              ; bank 3
EECON2  equ 0d
Z       equ 2
RP0     equ 5
RP1     equ 6
pkt     equ 24              ; A5 5A addrL addrH data[8] crc32[4]
body    equ 28
zeros   equ 38
        cblock 70           ; same RAM across all four banks
nextL
nextH
crc0
crc1
crc2
crc3
nbits
addrL
addrH
flags
ticks
response
idle
gap
        endc

        org 0000
        nop
        bsf PCLATH,3
        bsf PCLATH,4
        goto entry

        org 1e88
entry:
        clrf INTCON
        clrf STATUS
        clrf flags
        call disarm
        movlw zeros
        movwf FSR
init_zero:
        clrf INDF
        incf FSR,f
        btfsc FSR,3
        goto init_zero
; A fresh full-image check precedes every application launch after reset.
        call manifest_addr
load_manifest:
        call read_word
        movf EEDATA,w
        movwf INDF
        incf FSR,f
        movf EEDATH,w
        movwf INDF
        incf FSR,f
        btfss addrL,2
        goto load_manifest
        bcf STATUS,RP1
        call validate
        btfsc STATUS,Z
        bsf flags,0

        bsf STATUS,RP0
        bsf TRISC,6
        bsf TRISC,7
        movlw 40            ; BRGH=1, SPBRG=64, 9615 baud nominal
        movwf SPBRG
        movlw 24
        movwf TXSTA
        bcf STATUS,RP0
        movlw 90
        movwf RCSTA
        movlw 31            ; Timer1 internal, 1:8
        movwf T1CON
window:
        movlw 08
        movwf ticks
        clrf TMR1H
        clrf TMR1L
        bcf PIR1,0
seek:
        movlw pkt
        movwf FSR
        call crc_init
wait_rx:
        clrwdt
        btfss PIR1,0
        goto poll
        bcf PIR1,0
        btfss flags,0       ; uncommitted or damaged image stays in recovery
        goto poll
        decfsz ticks,f
        goto poll
        goto launch
poll:
        btfsc RCSTA,1       ; OERR
        goto overrun
        btfsc PIR1,5
        goto got_byte
        decfsz idle,f
        goto wait_rx
        decfsz gap,f
        goto wait_rx
        goto seek           ; drop incomplete frame after serial silence
overrun:
        bcf RCSTA,4
        bsf RCSTA,4
        goto seek
got_byte:
        btfss RCSTA,2       ; FERR belongs to the front FIFO byte
        goto receive
        movf RCREG,w
        goto seek
receive:
        movlw 10
        movwf gap
        movf RCREG,w
        movwf INDF
        movf FSR,w
        andlw 0xfe
        xorlw pkt
        btfss STATUS,Z
        goto accumulate
        movlw 0xa5
        btfsc FSR,0
        movlw 5a
        xorwf INDF,w
        btfss STATUS,Z
        goto seek
accumulate:
        movf INDF,w
        call crc_byte
        incf FSR,f
        movf FSR,w
        xorlw pkt+10
        btfss STATUS,Z
        goto wait_rx
        call residue
        btfss STATUS,Z
        goto reject
        incf pkt+3,w
        btfsc STATUS,Z
        goto control
; Only the next logical address is accepted. The wire never supplies a
; physical destination. Once next reaches 1E80 only a commit can follow.
        movf pkt+2,w
        xorwf nextL,w
        btfss STATUS,Z
        goto reject
        movf pkt+3,w
        xorwf nextH,w
        btfss STATUS,Z
        goto reject
        movf nextH,w
        xorlw 1e
        btfss STATUS,Z
        goto check_width
        btfsc nextL,7
        goto check_end
check_width:
        movf body+1,w
        iorwf body+3,w
        iorwf body+5,w
        iorwf body+7,w
        andlw 0xc0
        btfss STATUS,Z
        goto reject
        movf nextL,w
        iorwf nextH,w
        btfss STATUS,Z
        goto normal_row
; Invalidate and read back the separate marker BEFORE changing any app row.
        bcf flags,0
        call manifest_addr
        movlw zeros
        movwf FSR
        call write_row
        btfss STATUS,Z
        goto failed
        ; write_row leaves the address at the next physical row (1E84)
        goto send_row
normal_row:
        movf nextL,w
        movwf addrL
        movf nextH,w
        movwf addrH
send_row:
        call point_body
        call write_row
        btfss STATUS,Z
        goto failed
        movlw 04
        addwf nextL,f
        btfsc STATUS,0
        incf nextH,f
        goto ack
check_end:
        call validate
        btfss STATUS,Z
        goto failed
        call manifest_addr
        call write_row
        btfss STATUS,Z
        goto failed
        bsf flags,0
        call disarm
        movlw 43
        goto reply
control:
        incf pkt+2,w
        btfsc STATUS,Z
        goto identify
        xorlw 0xff
        btfss STATUS,Z
        goto dump_check
        ; BEGIN requires the fixed BEGIN CRC (A5 5A FE FF "OMF1BOOT") in addition
        ; to a valid 32-bit frame CRC. This is a noise guard, not a secret.
        movlw 75
        xorwf pkt+0c,f
        movlw 10
        xorwf pkt+0d,f
        movlw 46
        xorwf pkt+0e,f
        movlw 87
        xorwf pkt+0f,w
        iorwf pkt+0e,w
        iorwf pkt+0d,w
        iorwf pkt+0c,w
        btfss STATUS,Z
        goto reject
        clrf nextL
        clrf nextH
ack:
        movlw 06
        goto reply
failed:
        call disarm
        movlw 18
        goto reply
reject:
        movlw 15
        goto reply
identify:
        movlw 4a            ; distinguish v1.1 from v1.0 (49)
reply:
        movwf response
        movlw 0xb1
        call put
        movf response,w
        call put
        movf nextL,w
        call put
        movf nextH,w
        call put
        goto window
put:
        btfss PIR1,4
        goto put
        movwf TXREG
        return
disarm:
        movlw 0xff
        movwf nextL
        movwf nextH
        return
launch:
        clrf T1CON
        bsf STATUS,RP0
drain:
        btfss TXSTA,1
        goto drain
        clrf TXSTA
        bcf STATUS,RP0
        clrf RCSTA
        clrf PIR1
        goto 1e84

; Check four manifest tags before scanning program memory in logical order.
; CRC-32/ISO-HDLC over the relocated 4 words then 0004..1E7F, low byte first.
validate:
        call point_body
tags:
        incf FSR,f
        movf INDF,w
        xorlw 2a
        btfss STATUS,Z
        return
        incf FSR,f
        btfsc FSR,3
        goto tags
        call crc_init
        call manifest_addr
        bsf addrL,2
scan:
        call read_word
        movf EEDATA,w
        call crc_byte
        movf EEDATH,w
        call crc_byte
        movf addrH,w
        xorlw 1e
        btfss STATUS,Z
        goto scan
        ; Postincrement reaches 1E85..87 (bit 2), wraps at 1E88
        ; (bit 3), then stops at 1E80 after reading 0004..1E7F.
        btfss addrL,7
        goto scan
        btfsc addrL,2
        goto scan
        btfsc addrL,3
        goto wrap
        bcf STATUS,RP1
; manifest_addr also selects body. read_word and crc_byte preserve FSR.
; Fold only the four low bytes into the CRC, skipping marker tags.
digest:
        movf INDF,w
        call crc_byte
        incf FSR,f
        incf FSR,f
        btfsc FSR,3
        goto digest
        goto residue
wrap:
        clrf addrH
        movlw 04
        movwf addrL
        goto scan

; Both the marker address and its buffer. Fall through to point_body.
manifest_addr:
        movlw 80
        movwf addrL
        movlw 1e
        movwf addrH
point_body:
        movlw body
        movwf FSR
        return
; Address from common RAM only, return in bank 2. Postincrement for scans.
set_addr:
        bsf STATUS,RP1
        movf addrL,w
        movwf EEADR
        movf addrH,w
        movwf EEADRH
        incfsz addrL,f
        return
        incf addrH,f
        return
read_word:
        call set_addr
        bsf STATUS,RP0
        movlw 80
        movwf EECON1
        bsf EECON1,0
        nop
        nop
        bcf STATUS,RP0
        return

; Four consecutive latches. All interrupts are disabled. Verify all four
; words via independent program reads before reporting any success.
write_row:
        call set_addr
        movf INDF,w
        movwf EEDATA
        incf FSR,f
        movf INDF,w
        movwf EEDATH
        incf FSR,f
        bsf STATUS,RP0
        movlw 84
        movwf EECON1
        movlw 55
        movwf EECON2
        movlw 0xaa
        movwf EECON2
        bsf EECON1,1
        nop
        nop
        bcf EECON1,2
        bcf STATUS,RP0
        btfsc FSR,3
        goto write_row
        movlw 04
        subwf addrL,f
        btfss STATUS,0
        decf addrH,f
        movlw 08
        subwf FSR,f
verify_row:
        call read_word
        movf INDF,w
        xorwf EEDATA,w
        btfss STATUS,Z
        goto verify_return
        incf FSR,f
        movf INDF,w
        xorwf EEDATH,w
        btfss STATUS,Z
        goto verify_return
        incfsz FSR,f        ; keep Z from the high-byte comparison
        btfsc FSR,3
        goto verify_row
verify_return:
        bcf STATUS,RP1
        return

crc_init:
        movlw 0xff
        movwf crc0
        movwf crc1
        movwf crc2
        movwf crc3
        return
crc_byte:
        xorwf crc0,f
        movlw 08
        movwf nbits
shift:
        bcf STATUS,0
        rrf crc3,f
        rrf crc2,f
        rrf crc1,f
        rrf crc0,f
        btfss STATUS,0
        goto next_bit
        movlw 20
        xorwf crc0,f
        movlw 83
        xorwf crc1,f
        movlw 0xb8
        xorwf crc2,f
        movlw 0xed
        xorwf crc3,f
next_bit:
        decfsz nbits,f
        goto shift
        return
; Destructive final comparison. The next frame or scan starts with crc_init.
residue:
        movlw 0xe3
        xorwf crc0,f
        movlw 20
        xorwf crc1,f
        movlw 0xbb
        xorwf crc2,f
        movlw 0xde
        xorwf crc3,w
        iorwf crc2,w
        iorwf crc1,w
        iorwf crc0,w
        return
; After INCF and XORLW FF, W=01 selects FFFD. Only the disarmed
; state (nextH=FF) allows reads. There is no host-supplied address.
; Stream all 8192 physical words little-endian. No EEPROM or config.
; A complete stream restarts the normal window for a second read.
dump_check:
        xorlw 01
        btfss STATUS,Z
        goto reject
        incfsz nextH,w
        goto reject
        clrf addrL
        clrf addrH
send_word:
        clrwdt
        call read_word
        movf EEDATA,w
        bcf STATUS,RP1
        call put
        bsf STATUS,RP1
        movf EEDATH,w
        bcf STATUS,RP1
        call put
        btfss addrH,5
        goto send_word
        goto window
end_code:
        if end_code > 2000
        error "loader exceeds protected page"
        endif
        end
