
;; Context help for the installed package. Keep F1 behavior scoped to our commands.
(defun gs:help-path (/ root p)
  (foreach root (list (getenv "ProgramFiles") (getenv "ProgramData") (getenv "AppData"))
    (if (and root (not p))
      (setq p (findfile (strcat root "/Autodesk/ApplicationPlugins/GeomaticsSurvey.bundle/Contents/Survey.chm")))))
  p)

(defun gs:register-help (/ path name)
  (if (setq path (gs:help-path))
    (foreach name '("GEOMAREA" "GEOMCOORD" "GEOMTABLE" "GEOMEXPORT" "GEOMNUMBER" "GEOMBEARING" "GEOMDEMO" "GEOMHELP")
      (setfunhelp (strcat "c:" name) path (strcase name T) "HH_DISPLAY_TOPIC"))
    (prompt "\nSurvey.chm not found. Check the GeomaticsSurvey.bundle installation.")))
(gs:register-help)
(princ)
