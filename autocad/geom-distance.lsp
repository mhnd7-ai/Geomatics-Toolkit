;; Educational tool: distance between two selected points in drawing units.
(defun c:GEOMDIST (/ p q)
  (setq p (getpoint "\nFirst point: "))
  (if p
    (progn
      (setq q (getpoint p "\nSecond point: "))
      (if q (princ (strcat "\nDistance: " (rtos (distance p q) 2 4))))))
  (princ))
