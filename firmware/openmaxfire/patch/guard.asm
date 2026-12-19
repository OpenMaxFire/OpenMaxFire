; OpenMaxFire application patch 1. PIC16F877A, offline tests only.
; The builder supplies addresses for each authenticated firmware.
; This code cannot authorize a physical handoff. See model_gate below.
        list p=16f877a, r=hex
        errorlevel -302
STATUS  equ 03
FSR     equ 04
PCLATH  equ 0A
INTCON  equ 0B
Z       equ 2
CARRY   equ 0
RP0     equ 5
GIE     equ 7

; Only out-of-range CR reads take this branch. Stock has cleared the
; result byte and subtracted the size of the table from the index.
        org CRHOOK
        goto marker
        org 17f3
marker:
        addlw CROFFSET          ; W = register - F0
        andlw 0xfe              ; Z iff F0 or F1
        movlw 0x4f              ; MOVLW preserves Z
        btfsc REGIDX,0
        movlw 0xa1              ; A | patch version 1
        btfsc STATUS,Z
        movwf REGVAL
        goto CRDONE
resume:
        bsf STATUS,RP0
        bsf INTCON,GIE
        goto CWDONE
next_page:
        bsf PCLATH,3
        goto interlocks

; Format 04 has no CW0F. At this branch Z is set only for index 0F.
; The later images reuse the CW0F handler and remove its dead loop.
        if OLD
        org 1097
        goto request
        endif
        org HANDLER
request:
        if OLD
        btfss STATUS,Z
        goto CWDONE
        else
        bsf STATUS,RP0
        endif
; Freeze before sampling. A timer ISR can change 4C.7 even while the
; argument is being compared. Every subsequent rejection restores GIE.
        btfss INTCON,GIE
        goto CWDONE
freeze:
        bcf INTCON,GIE
        btfsc INTCON,GIE
        goto freeze
; Require exact ASCII argument, not the parser's aliased nibbles.
        movf RAWARG,w
        xorlw 39
        btfss STATUS,Z
        goto resume
        movf RAWARG+1,w
        xorlw 36
        btfss STATUS,Z
        goto resume
; Ambient/board register veto only. Negative, zero and high values fail.
        decf BOARD,w
        sublw 14                ; synthetic range 01..15 inclusive
        btfss STATUS,CARRY
        goto resume
; Original address high digit, three places back in the circular buffer.
; ASCII '0' plus decoded 0F excludes stale conversion scratch. An invalid
; second nibble after '0' reuses zero. 78 is parser scratch on the way out.
        swapf FSR,w
        movwf 78
        movlw RING+3
        subwf FSR,w
        btfss STATUS,CARRY
        addlw 0xc0-RING
        addlw RING
        movwf FSR
        movf 00,w
        xorlw 30
        iorwf 40,w              ; bank 1 C0: buffered bytes
        bcf STATUS,RP0
        iorwf 29,w              ; convection demand
        iorwf 33,w              ; exhaust demand
        iorwf 34,w              ; latched exhaust feedback
        iorwf ALARMS,w
        iorwf BUTTON,w          ; synthetic button
        iorwf BUTTON+1,w        ; physical panel
        iorwf TC+1,w            ; igniter current
        swapf 78,w
        movwf FSR
        btfss STATUS,Z
        goto resume
        goto next_page
request_end:
        if request_end > LIMIT
        error "guard overruns original handler"
        endif

        org 1e5f
interlocks:
        movf 4c,w
        xorlw 20                ; only exact Off, no masked aliases
        btfss STATUS,Z
        goto denied
        decf TC,w
        sublw 05                ; 01..06 raw test points, NOT degrees
        btfss STATUS,CARRY
        goto denied
        btfss 35,7              ; tach refresh since shutdown
        goto denied
        btfss 43,5              ; feeder inhibit required
        goto denied
        btfsc TC-1,5            ; air pump
        goto denied
        btfsc SELECTOR,5        ; pending start
        goto denied
        btfsc 30,6              ; shutdown / invalid sample
        goto denied
        movf 06,w
        andlw 2a                ; RB1, RB3, RB5
        btfss STATUS,Z
        goto denied
        movf 07,w
        andlw 03                ; RC0/1 igniters
        btfss STATUS,Z
        goto denied
model_gate:
; PCLATH is five bits on this PIC. A reserved bit supplies no physical
; permission. Only the isolated test CPU models a fresh cold witness here.
        btfss PCLATH,7
        goto denied
warm:
        clrf 18                 ; stop application receiver
        clrf PCLATH
        goto 0000               ; warm entry through unchanged vector
denied:
        bcf PCLATH,3
        goto resume
        if $ > 1e80
        error "guard crosses the loader boundary"
        endif
        end
