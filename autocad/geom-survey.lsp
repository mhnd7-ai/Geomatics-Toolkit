;; Geomatics Toolkit | AutoCAD for Windows, model space, WCS.
;; POINTs and lightweight polylines. XY distances in drawing units.
(vl-load-com)

(defun gs:fmt (x) (vl-string-translate "," "." (rtos x 2 4)))

(defun gs:height (/ h)
  (initget 6)
  (if (setq h (getdist "\nText height <1>: ")) h 1.0))

(defun gs:select (types / ss i out)
  (if (= 1 (getvar "TILEMODE"))
    (progn
      (prompt (strcat "\nSelect " types " in model space: "))
      (if (setq ss (ssget (list (cons 0 types))))
        (progn
          (setq i (sslength ss))
          (repeat i
            (setq i (1- i) out (cons (ssname ss i) out))))
        (prompt "\nNothing selected.")))
    (prompt "\nSwitch to the Model tab first."))
  out)

(defun gs:closed (d) (= 1 (logand 1 (cdr (assoc 70 d)))))

;; Keep each bulge with its outgoing edge. Convert OCS to WCS.
(defun gs:vertices (e / d z item verts)
  (setq d (entget e) z (cdr (assoc 38 d)))
  (if (null z) (setq z 0.0))
  (foreach item d
    (cond
      ((= 10 (car item))
        (setq verts (cons (list (trans (append (cdr item) (list z)) e 0) 0.0) verts)))
      ((and verts (= 42 (car item)))
        (setq verts (cons (list (caar verts) (cdr item)) (cdr verts))))))
  (reverse verts))

(defun gs:points (/ e d v pts)
  (foreach e (gs:select "POINT,LWPOLYLINE")
    (setq d (entget e))
    (if (= "POINT" (cdr (assoc 0 d)))
      (setq pts (cons (cdr (assoc 10 d)) pts))
      (foreach v (gs:vertices e) (setq pts (cons (car v) pts)))))
  (reverse pts))

(defun gs:label (p s h rot)
  (if (null (entmake (list '(0 . "TEXT") (cons 10 p) (cons 40 h)
                           (cons 1 s) (cons 50 rot) (cons 7 (getvar "TEXTSTYLE")))))
    (prompt "\nCould not create text. Check layer and style.")))

(defun gs:offset (p h) (mapcar '+ p (list (* 0.5 h) (* 0.5 h) 0.0)))

(defun c:GEOMCOORD (/ pts h p)
  (if (setq pts (gs:points))
    (progn
      (setq h (gs:height))
      (foreach p pts
        (gs:label (gs:offset p h)
          (strcat "X=" (gs:fmt (car p)) " Y=" (gs:fmt (cadr p)) " Z=" (gs:fmt (caddr p))) h 0.0))))
  (princ))

(defun gs:row (i p)
  (list (itoa i) (gs:fmt (car p)) (gs:fmt (cadr p)) (gs:fmt (caddr p))))

(defun c:GEOMEXPORT (/ *error* pts path f i p row)
  (defun *error* (msg)
    (if f (close f))
    (prompt (strcat "\nExport stopped. Check for a partial CSV. " msg)) (princ))
  (if (and (setq pts (gs:points))
           (setq path (getfiled "Save WCS coordinates" "survey.csv" "csv" 1)))
    (if (setq f (open path "w"))
      (progn
        (write-line "ID,X,Y,Z" f)
        (setq i 0)
        (foreach p pts
          (setq i (1+ i) row (gs:row i p))
          (write-line (strcat (car row) "," (cadr row) "," (caddr row) "," (cadddr row)) f))
        (close f) (setq f nil)
        (prompt (strcat "\nExported rows: " (itoa i))))
      (prompt "\nCould not write CSV.")))
  (princ))

(defun gs:cells (tbl i values / j val)
  (setq j 0)
  (foreach val values
    (vla-SetText tbl i j val)
    (setq j (1+ j))))

(defun c:GEOMTABLE (/ *error* pts atpt space tbl i p h)
  (defun *error* (msg)
    (if tbl (vl-catch-all-apply 'vla-Delete (list tbl)))
    (prompt (strcat "\nTable stopped. " msg)) (princ))
  (if (and (setq pts (gs:points)) (setq atpt (getpoint "\nTable top left: ")))
    (progn
      (setq h (gs:height)
            space (vla-get-ModelSpace (vla-get-ActiveDocument (vlax-get-acad-object)))
            tbl (vla-AddTable space (vlax-3d-point (trans atpt 1 0))
                             (+ 2 (length pts)) 4 (* 3 h) (* 20 h)))
      (vla-put-RegenerateTableSuppressed tbl :vlax-true)
      (vla-put-TitleSuppressed tbl :vlax-false)
      (vla-put-HeaderSuppressed tbl :vlax-false)
      (vla-SetTextHeight tbl 7 h)
      (vla-SetText tbl 0 0 "WCS coordinates")
      (gs:cells tbl 1 '("ID" "X" "Y" "Z"))
      (setq i 0)
      (foreach p pts
        (setq i (1+ i))
        (gs:cells tbl (1+ i) (gs:row i p)))
      (vla-put-RegenerateTableSuppressed tbl :vlax-false)
      (setq tbl nil)))
  (princ))

(defun gs:measure (e / obj)
  (setq obj (vlax-ename->vla-object e))
  (list (vla-get-Area obj) (vla-get-Length obj)))

(defun c:GEOMAREA (/ ents e d m a per n)
  (if (setq ents (gs:select "LWPOLYLINE"))
    (progn
      (setq a 0.0 per 0.0 n 0)
      (foreach e ents
        (setq d (entget e))
        (prompt (strcat "\nHandle " (cdr (assoc 5 d))))
        (if (and (gs:closed d)
                 (not (vl-catch-all-error-p (setq m (vl-catch-all-apply 'gs:measure (list e)))))
                 (> (car m) 0.0))
          (progn
            (setq a (+ a (car m)) per (+ per (cadr m)) n (1+ n))
            (prompt (strcat " | Area=" (gs:fmt (car m)) " | Perimeter=" (gs:fmt (cadr m)))))
          (prompt " | Skipped open, zero-area or unreadable boundary.")))
      (prompt (strcat "\nCount=" (itoa n) " | Total area=" (gs:fmt a)
                      " | Total perimeter=" (gs:fmt per)))))
  (princ))

(defun gs:center (e / lo hi)
  (vla-GetBoundingBox (vlax-ename->vla-object e) 'lo 'hi)
  (mapcar '(lambda (x y) (/ (+ x y) 2.0)) (vlax-safearray->list lo) (vlax-safearray->list hi)))

(defun c:GEOMNUMBER (/ ents e d h i prefix p)
  (if (setq ents (gs:select "POINT,LWPOLYLINE"))
    (progn
      (initget 6)
      (setq i (getint "\nFirst positive number <1>: "))
      (if (null i) (setq i 1))
      (setq prefix (getstring T "\nPrefix <none>: ") h (gs:height))
      (foreach e ents
        (setq d (entget e)
              p (cond ((= "POINT" (cdr (assoc 0 d))) (gs:offset (cdr (assoc 10 d)) h))
                      ((gs:closed d) (gs:center e))))
        (if p
          (progn
            (gs:label p (strcat prefix (itoa i)) h 0.0)
            (setq i (1+ i)))
          (prompt "\nSkipped open polyline.")))))
  (princ))

;; Azimuth clockwise from WCS +Y. atan takes (y,x), so swap deltas.
(defun gs:edge (a b / dx dy az len)
  (setq dx (- (car b) (car a)) dy (- (cadr b) (cadr a))
        len (sqrt (+ (* dx dx) (* dy dy))))
  (if (> len 1e-10)
    (progn
      (setq az (* (/ 180.0 pi) (atan dx dy)))
      (if (< az 0.0) (setq az (+ 360.0 az)))
      (if (>= az 359.99995) (setq az 0.0))
      (list len az (atan dy dx)))))

(defun gs:annotate (a b h / m rot mid s pos)
  (if (setq m (gs:edge a b))
    (progn
      (setq rot (caddr m)
            mid (mapcar '(lambda (x y) (/ (+ x y) 2.0)) a b)
            s (strcat "L=" (gs:fmt (car m)) " Az=" (gs:fmt (cadr m)) " deg"))
      (if (or (> rot (/ pi 2)) (< rot (/ pi -2))) (setq rot (+ rot pi)))
      (setq pos (polar (polar mid (+ rot (/ pi 2)) (* 0.6 h)) (+ rot pi) (* 0.3 h (strlen s))))
      (gs:label pos s h rot)
      (prompt (strcat "\n" s)))
    (prompt "\nSkipped zero XY length.")))

(defun c:GEOMBEARING (/ ents h e d vs)
  (if (setq ents (gs:select "LINE,LWPOLYLINE"))
    (progn
      (setq h (gs:height))
      (foreach e ents
        (setq d (entget e))
        (if (= "LINE" (cdr (assoc 0 d)))
          (gs:annotate (cdr (assoc 10 d)) (cdr (assoc 11 d)) h)
          (progn
            (setq vs (gs:vertices e))
            (if (gs:closed d) (setq vs (append vs (list (car vs)))))
            (while (cdr vs)
              (if (zerop (cadar vs))
                (gs:annotate (caar vs) (caadr vs) h)
                (prompt "\nSkipped arc segment."))
              (setq vs (cdr vs))))))))
  (princ))

(prompt "\nSurvey loaded: GEOMCOORD GEOMEXPORT GEOMAREA GEOMTABLE GEOMNUMBER GEOMBEARING")
(princ)

;; Optional practice geometry. Refuse to add objects to occupied model space.
(defun c:GEOMDEMO ()
  (cond
    ((or (/= 1 (getvar "TILEMODE")) (ssget "_X" '((410 . "Model"))))
      (prompt "\nUse a new empty drawing on the Model tab."))
    ((and
       (entmake '((0 . "LWPOLYLINE") (100 . "AcDbEntity") (100 . "AcDbPolyline")
                  (90 . 4) (70 . 1) (10 0.0 0.0) (10 100.0 0.0)
                  (10 100.0 60.0) (10 0.0 60.0)))
       (entmake '((0 . "LWPOLYLINE") (100 . "AcDbEntity") (100 . "AcDbPolyline")
                  (90 . 4) (70 . 1) (10 160.0 0.0) (10 200.0 0.0)
                  (10 200.0 30.0) (10 160.0 30.0))))
      (vla-ZoomExtents (vlax-get-acad-object))
      (prompt "\nTwo rectangles created. Run GEOMAREA and select both."))
    (T (prompt "\nDemo incomplete. Check the active layer.")))
  (princ))
(prompt "\nGEOMDEMO creates practice parcels in a blank drawing.")
(princ)
