;; Load with APPLOAD and run GEOMIMPORTXYZ in a drawing using metre WCS units.
;; Expects a headerless easting,northing,elevation file from survey_points.py.

(defun geom:parse-xyz (line / first second x y z)
  (setq first (vl-string-search "," line))
  (if first
    (setq second (vl-string-search "," line (1+ first))))
  (if (and first second (> first 0) (> second (1+ first))
           (< (1+ second) (strlen line))
           (not (vl-string-search "," line (1+ second))))
    (progn
      (setq x (distof (substr line 1 first) 2)
            y (distof (substr line (+ first 2) (- second first 1)) 2)
            z (distof (substr line (+ second 2)) 2))
      (if (and x y z) (list x y z))))
)

(defun c:GEOMIMPORTXYZ (/ *error* filename handle line xyz points row invalid created failed)
  (defun *error* (message)
    (if handle (close handle))
    (foreach entity created (entdel entity))
    (if message (princ (strcat "\nImport stopped: " message)))
    (princ))
  (if (setq filename (getfiled "Select toolkit XYZ point file" "" "csv" 0))
    (if (setq handle (open filename "r"))
      (progn
        (setq row 0)
        (while (and (not invalid) (setq line (read-line handle)))
          (setq row (1+ row)
                xyz (geom:parse-xyz line))
          (if xyz
            (setq points (cons xyz points))
            (setq invalid row)))
        (close handle)
        (setq handle nil)
        (cond
          (invalid (princ (strcat "\nInvalid XYZ coordinates at line " (itoa invalid) ".")))
          ((null points) (princ "\nThe file contains no points."))
          (T
            (setq points (reverse points))
            (while (and points (not failed))
              (if (entmake (list '(0 . "POINT") (cons 10 (car points))))
                (setq created (cons (entlast) created))
                (setq failed T))
              (setq points (cdr points)))
            (if failed
              (progn
                (foreach entity created (entdel entity))
                (princ "\nCould not create the points. Import rolled back."))
              (princ (strcat "\nImported " (itoa (length created)) " points."))))))
      (princ "\nCould not open the XYZ file.")))
  (princ)
)
