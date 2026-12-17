C=======================================================================
C
C     FATLIF   FATIGUE LIFE OF STEEL DETAILS FROM MEASURED STRESS
C              HISTORIES
C
C     RAINFLOW COUNTING (ASTM E1049-85, THREE-POINT METHOD), MEAN
C     STRESS CORRECTION, BILINEAR S-N CURVE WITH KNEE AND CUT-OFF,
C     PALMGREN-MINER DAMAGE SUMMATION OVER SEVERAL LOAD CASES.
C
C     VERSION 3.0   1987-06   STRUCTURES GROUP, FIRST RELEASE
C     VERSION 3.2   1989-03   HYSTERESIS GATE ON PEAK-VALLEY FILTER
C     VERSION 3.3   1991-11   GERBER OPTION, VARIABLE HISTOGRAM BINS,
C                             TEN MOST DAMAGING CYCLES TABLE
C     VERSION 3.4   1994-02   TOTAL REVERSALS AND RETENTION SUMMARY
C
C     UNIT 5   INPUT DECK  (SEE FATLIF.DOC)
C     UNIT 6   REPORT
C
C=======================================================================
      PROGRAM FATLIF
      COMMON /MATL/ SU, SY, FAT, XM1, XM2, SD, NKNEE, NCUT
      COMMON /OPTS/ IMEAN, ISN, NBIN
      CHARACTER*72 TITLE
      CHARACTER*8 CASEID
      REAL S(4000), PV(4000)
      REAL CR(4000), CM(4000), CN(4000), CE(4000), CD(4000)
      REAL HC(20), HD(20)
      INTEGER IDX(4000)
      DOUBLE PRECISION DTOT, DCASE
C
C     ---- MATERIAL, S-N CURVE AND OPTIONS ----
C
      READ (5,'(A72)') TITLE
      READ (5,'(4I5)') NCASE, IMEAN, ISN, NBIN
      READ (5,'(5F10.0)') SU, SY, FAT, XM1, XM2
      READ (5,'(2I10)') NKNEE, NCUT
      READ (5,'(F10.3)') SCF
      IF (NBIN .LE. 0) NBIN = 10
      IF (NBIN .GT. 20) NBIN = 20
      IF (NKNEE .LE. 0) NKNEE = 5000000
      IF (NCUT .LE. 0) NCUT = 100000000
C
C     STRESS RANGE AT THE KNEE OF THE S-N CURVE
C
      SD = REAL(DBLE(FAT) * (2.0D6 / DBLE(NKNEE)) ** (1.0D0/DBLE(XM1)))
C
C     STRESS CONCENTRATION FACTOR APPLIED TO THE NOMINAL STRESSES
C
      KT = SCF
C
      WRITE (6,900) TITLE
      WRITE (6,901) SU, SY, FAT, XM1, XM2, NKNEE, SD, NCUT, SCF, KT
      IF (IMEAN .EQ. 0) WRITE (6,902)
      IF (IMEAN .EQ. 1) WRITE (6,903)
      IF (IMEAN .EQ. 2) WRITE (6,904)
      IF (ISN .EQ. 1) WRITE (6,905)
      IF (ISN .NE. 1) WRITE (6,906)
C
      DTOT = 0.0D0
      HTOT = 0.0
      NTOTR = 0
C
C     ---- LOAD CASES ----
C
      DO 500 IC = 1, NCASE
      READ (5,'(A8,I5,I10,2F10.2)') CASEID, NPTS, NREP, GATE, HRS
      IF (NPTS .GT. 4000) NPTS = 4000
      READ (5,'(8F10.2)') (S(I), I = 1, NPTS)
      DO 110 I = 1, NPTS
         S(I) = S(I) * KT
  110 CONTINUE
C
      SMAX = S(1)
      SMIN = S(1)
      DO 120 I = 2, NPTS
         IF (S(I) .GT. SMAX) SMAX = S(I)
         IF (S(I) .LT. SMIN) SMIN = S(I)
  120 CONTINUE
C
      CALL PKVLY (S, NPTS, GATE, PV, NPV)
      IPCT = 100 * NPV / NPTS
      NREV = NREP * NPV
      NTOTR = NTOTR + NREV
C
      CALL RAINFL (PV, NPV, CR, CM, CN, NC, NHALF, IPASS)
C
C     DAMAGE OF EACH COUNTED CYCLE, ONE BLOCK
C
      FULL = 0.0
      DBLK = 0.0
      RMAX = 0.0
      DO 200 K = 1, NC
         FULL = FULL + CN(K)
         CE(K) = EQRNG (CR(K), CM(K))
         CD(K) = CN(K) * DAMONE (CE(K))
         DBLK = DBLK + CD(K)
         IF (CR(K) .GT. RMAX) RMAX = CR(K)
  200 CONTINUE
C
      WRITE (6,910) IC, CASEID, NPTS, NREP, HRS, GATE
      WRITE (6,911) SMAX, SMIN, NPV, IPCT, NREV
      WRITE (6,912) IPASS, NC, FULL, NHALF
C
C     ---- RANGE HISTOGRAM ----
C
      DO 210 J = 1, NBIN
         HC(J) = 0.0
         HD(J) = 0.0
  210 CONTINUE
      IF (RMAX .GT. 0.0) THEN
         BW = RMAX / REAL(NBIN)
         DO 220 K = 1, NC
            IB = INT(CR(K) / BW) + 1
            IF (IB .GT. NBIN) IB = NBIN
            HC(IB) = HC(IB) + CN(K)
            HD(IB) = HD(IB) + CD(K)
  220    CONTINUE
         WRITE (6,913)
         DO 230 J = 1, NBIN
            R1 = BW * REAL(J-1)
            R2 = BW * REAL(J)
            WRITE (6,914) J, R1, R2, HC(J), HD(J)
  230    CONTINUE
      ENDIF
C
C     ---- TEN MOST DAMAGING CYCLES ----
C
      DO 300 I = 1, NC
         IDX(I) = I
  300 CONTINUE
      NTOP = MIN(10, NC)
      DO 320 I = 1, NTOP
         DO 310 J = I+1, NC
            IF (CD(IDX(J)) .GT. CD(IDX(I))) THEN
               ITMP = IDX(I)
               IDX(I) = IDX(J)
               IDX(J) = ITMP
            ENDIF
  310    CONTINUE
  320 CONTINUE
      IF (NTOP .GT. 0) WRITE (6,915)
      DO 330 I = 1, NTOP
         K = IDX(I)
         MCLS = NINT(CM(K) / 25.0)
         WRITE (6,916) I, K, CR(K), CM(K), MCLS, CE(K), CN(K), CD(K)
  330 CONTINUE
C
C     ---- CASE SUMMARY ----
C
      DCASE = DBLE(DBLK) * DBLE(NREP)
      DTOT = DTOT + DCASE
      HTOT = HTOT + HRS * REAL(NREP)
      IF (DBLK .GT. 0.0) THEN
         BLOCKS = 1.0 / DBLK
         WRITE (6,917) DBLK, DCASE, BLOCKS
      ELSE
         WRITE (6,918) DBLK, DCASE
      ENDIF
  500 CONTINUE
C
C     ---- ALL CASES ----
C
      WRITE (6,920) NCASE, HTOT, NTOTR, DTOT
      IF (DTOT .GT. 0.0D0) THEN
         FLIFE = REAL(DBLE(HTOT) / DTOT)
         WRITE (6,921) FLIFE
         IF (DTOT .GE. 1.0D0) WRITE (6,922)
         IF (DTOT .LT. 1.0D0) WRITE (6,923)
      ELSE
         WRITE (6,924)
      ENDIF
      STOP
C
  900 FORMAT (1X,'FATLIF 3.4   FATIGUE LIFE FROM STRESS HISTORIES'/
     &        1X,A72/)
  901 FORMAT (1X,'ULTIMATE STRENGTH   ',F10.1,' MPA'/
     &        1X,'YIELD STRENGTH      ',F10.1,' MPA'/
     &        1X,'FAT CLASS (2E6)     ',F10.1,' MPA'/
     &        1X,'SLOPES M1, M2       ',2F6.2/
     &        1X,'KNEE AT             ',I10,' CYCLES, RANGE ',F9.3/
     &        1X,'CUT-OFF AT          ',I10,' CYCLES'/
     &        1X,'SCF                 ',F10.3,'   APPLIED AS ',I3)
  902 FORMAT (1X,'MEAN STRESS         NONE')
  903 FORMAT (1X,'MEAN STRESS         GOODMAN')
  904 FORMAT (1X,'MEAN STRESS         GERBER')
  905 FORMAT (1X,'S-N CURVE           BILINEAR WITH CUT-OFF')
  906 FORMAT (1X,'S-N CURVE           BILINEAR, NO CUT-OFF')
  910 FORMAT (/1X,'CASE',I3,2X,A8,'   POINTS',I6,'   REPEATS',I10,
     &        '   HOURS/BLOCK',F9.2,'   GATE',F8.2)
  911 FORMAT (1X,'  MAX ',F10.2,'  MIN ',F10.2,'  PEAK-VALLEY POINTS',
     &        I6,' (',I3,' PCT)','  REVERSALS IN LIFE',I12)
  912 FORMAT (1X,'  RAINFLOW PASS',I4,':',I6,' RANGES,',F9.1,
     &        ' FULL CYCLES,',I5,' HALF CYCLES')
  913 FORMAT (/1X,'   BIN      FROM        TO      CYCLES',
     &        '        DAMAGE')
  914 FORMAT (1X,I6,2F10.2,F12.1,E14.5)
  915 FORMAT (/1X,'  RANK CYCLE     RANGE      MEAN CLS  EQ.RANGE',
     &        '  CYCLES   DAMAGE/BLOCK')
  916 FORMAT (1X,I6,I6,2F10.2,I4,F10.2,F8.1,1PE15.5)
  917 FORMAT (/1X,'  DAMAGE PER BLOCK ',E14.6,'   IN LIFE ',E14.6,
     &        '   BLOCKS TO FAILURE ',E12.4)
  918 FORMAT (/1X,'  DAMAGE PER BLOCK ',E14.6,'   IN LIFE ',E14.6,
     &        '   NO DAMAGING CYCLES')
  920 FORMAT (//1X,'ALL',I3,' CASES   HOURS',F14.1,'   REVERSALS',I12,
     &        '   DAMAGE',D16.8)
  921 FORMAT (1X,'FATIGUE LIFE ',1PE13.5,' HOURS')
  922 FORMAT (1X,'*** DESIGN LIFE NOT MET ***')
  923 FORMAT (1X,'DESIGN LIFE MET')
  924 FORMAT (1X,'NO FATIGUE DAMAGE')
      END
C
C=======================================================================
C     PKVLY  -  PEAK-VALLEY FILTER WITH HYSTERESIS GATE
C=======================================================================
      SUBROUTINE PKVLY (S, NPTS, GATE, PV, NPV)
      REAL S(*), PV(*)
      NPV = 1
      PV(1) = S(1)
      IDIR = 0
      DO 20 I = 2, NPTS
         D = S(I) - PV(NPV)
         IF (IDIR .EQ. 0) THEN
            IF (D .NE. 0.0 .AND. ABS(D) .GE. GATE) THEN
               IDIR = 1
               IF (D .LT. 0.0) IDIR = -1
               NPV = NPV + 1
               PV(NPV) = S(I)
            ENDIF
         ELSE IF (D * REAL(IDIR) .GT. 0.0) THEN
            PV(NPV) = S(I)
         ELSE IF (D .NE. 0.0 .AND. ABS(D) .GE. GATE) THEN
            IDIR = -IDIR
            NPV = NPV + 1
            PV(NPV) = S(I)
         ENDIF
   20 CONTINUE
      RETURN
      END
C
C=======================================================================
C     RAINFL  -  RAINFLOW COUNT, ASTM E1049-85 SECTION 5.4.4
C                RANGES IN CR, MEANS IN CM, COUNTS (1.0 OR 0.5) IN CN
C=======================================================================
      SUBROUTINE RAINFL (PV, NPV, CR, CM, CN, NC, NHALF, IPASS)
      REAL PV(*), CR(*), CM(*), CN(*)
      REAL STK(4000)
      DATA NCALL /0/
      NCALL = NCALL + 1
      IPASS = NCALL
      NC = 0
      NHALF = 0
      N = 0
      DO 40 I = 1, NPV
         N = N + 1
         STK(N) = PV(I)
   10    IF (N .LT. 3) GO TO 40
         X = ABS(STK(N) - STK(N-1))
         Y = ABS(STK(N-1) - STK(N-2))
         IF (X .LT. Y) GO TO 40
         NC = NC + 1
         CR(NC) = Y
         CM(NC) = (STK(N-1) + STK(N-2)) / 2.0
         IF (N .EQ. 3) THEN
C           RANGE Y CONTAINS THE STARTING POINT: HALF CYCLE
            CN(NC) = 0.5
            NHALF = NHALF + 1
            STK(1) = STK(2)
            STK(2) = STK(3)
            N = 2
         ELSE
            CN(NC) = 1.0
            STK(N-2) = STK(N)
            N = N - 2
         ENDIF
         GO TO 10
   40 CONTINUE
C     RESIDUE: REMAINING RANGES ARE HALF CYCLES
      DO 50 I = 1, N-1
         NC = NC + 1
         CR(NC) = ABS(STK(I+1) - STK(I))
         CM(NC) = (STK(I+1) + STK(I)) / 2.0
         CN(NC) = 0.5
         NHALF = NHALF + 1
   50 CONTINUE
      RETURN
      END
C
C=======================================================================
C     EQRNG  -  EQUIVALENT FULLY REVERSED STRESS RANGE
C=======================================================================
      REAL FUNCTION EQRNG (R, SM)
      COMMON /MATL/ SU, SY, FAT, XM1, XM2, SD, NKNEE, NCUT
      COMMON /OPTS/ IMEAN, ISN, NBIN
      SA = R / 2.0
      SAR = SA
      IF (IMEAN .EQ. 1 .AND. SM .GT. 0.0) THEN
         SAR = SA / (1.0 - SM / SU)
      ELSE IF (IMEAN .EQ. 2) THEN
         SAR = SA / (1.0 - (SM / SU) * (SM / SU))
      ENDIF
      EQRNG = 2.0 * SAR
      RETURN
      END
C
C=======================================================================
C     DAMONE  -  DAMAGE OF ONE FULL CYCLE OF EQUIVALENT RANGE SR
C=======================================================================
      REAL FUNCTION DAMONE (SR)
      COMMON /MATL/ SU, SY, FAT, XM1, XM2, SD, NKNEE, NCUT
      COMMON /OPTS/ IMEAN, ISN, NBIN
      DOUBLE PRECISION DN
      DAMONE = 0.0
      IF (SR .LE. 0.0) RETURN
      IF (SR .GE. SD) THEN
         DN = 2.0D6 * (DBLE(FAT) / DBLE(SR)) ** DBLE(XM1)
      ELSE
         DN = DBLE(NKNEE) * (DBLE(SD) / DBLE(SR)) ** DBLE(XM2)
         IF (ISN .EQ. 1 .AND. DN .GT. DBLE(NCUT)) RETURN
      ENDIF
      DAMONE = REAL(1.0D0 / DN)
      RETURN
      END
