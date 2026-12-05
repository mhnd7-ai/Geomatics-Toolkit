;; Civil 3D for Windows. Local drawing coordinates of Civil 3D COGO points.
(defun geom:cogo-values (entity / obj)
  (setq obj (vlax-ename->vla-object entity))
  (list (vlax-get-property obj 'Easting)
        (vlax-get-property obj 'Northing)
        (vlax-get-property obj 'Elevation)))

(defun geom:pick-cogo (message / selection entity coords)
  (while (and (not coords) (setq selection (entsel message)))
    (setq entity (car selection))
    (if (= (strcase (cdr (assoc 0 (entget entity)))) "AECC_COGO_POINT")
      (progn
        (setq coords (vl-catch-all-apply 'geom:cogo-values (list entity)))
        (if (or (vl-catch-all-error-p coords) (not (vl-every 'numberp coords)))
          (progn (setq coords nil) (prompt "\nCannot read the point coordinates."))))
      (prompt "\nSelect a Civil 3D COGO point marker.")))
  coords)

(defun c:GEOMCOGOGRADE (/ start end run rise)
  (vl-load-com)
  (if (and (setq start (geom:pick-cogo "\nStart COGO point (Enter to stop): "))
           (setq end (geom:pick-cogo "\nEnd COGO point (Enter to stop): ")))
    (progn
      (setq run (distance (list (car start) (cadr start)) (list (car end) (cadr end)))
            rise (- (caddr end) (caddr start)))
      (prompt (strcat "\nHorizontal distance: " (rtos run 2 4)
                      "   Elevation change (end - start): " (rtos rise 2 4)))
      (if (> run 0.0)
        (prompt (strcat "\nGrade (100 x change / horizontal distance): "
                        (rtos (* 100.0 (/ rise run)) 2 4) "%"))
        (prompt "\nGrade is undefined: both points have the same horizontal position."))))
  (princ))
