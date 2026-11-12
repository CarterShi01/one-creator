!define OC_SCHEME_KEY "Software\Classes\contextoctopus"

!macro customInstall
  WriteRegStr SHCTX "${OC_SCHEME_KEY}" "" "URL:OC"
  WriteRegStr SHCTX "${OC_SCHEME_KEY}" "URL Protocol" ""
  WriteRegStr SHCTX "${OC_SCHEME_KEY}\DefaultIcon" "" '"$INSTDIR\${APP_EXECUTABLE_FILENAME}",0'
  WriteRegStr SHCTX "${OC_SCHEME_KEY}\shell\open\command" "" '"$INSTDIR\${APP_EXECUTABLE_FILENAME}" -- "%1"'
  CreateDirectory "$APPDATA\OC\updates\installed"
  ClearErrors
  CopyFiles /SILENT "$EXEPATH" "$APPDATA\OC\updates\installed\OC-${VERSION}-win-x64.exe"
  ${If} ${Errors}
    DetailPrint "OC could not retain its verified installer. In-app upgrade will stay disabled until this version is repaired."
  ${EndIf}
!macroend

!macro customUnInstall
  ${If} ${isUpdated}
    DetailPrint "OC replacement: preserving local role, execution receipts and authority."
  ${Else}
    IfFileExists "$INSTDIR\${APP_EXECUTABLE_FILENAME}" +5 0
      DetailPrint "OC cleanup component is missing. Repair the installation before uninstalling."
      MessageBox MB_OK|MB_ICONSTOP "OC cleanup component is missing. Repair OC before uninstalling. No product files were removed." /SD IDOK
      SetErrorLevel 1
      Quit

    StrCpy $R2 ""
    ReadEnvStr $R3 "CI"
    ReadEnvStr $R4 "OC_DESKTOP_LIFECYCLE_CI"
    ${If} $R3 == "true"
    ${AndIf} $R4 == "ephemeral-only"
      ReadEnvStr $R2 "OC_DESKTOP_LIFECYCLE_STATE_ROOT"
    ${EndIf}
    ${If} $R2 == ""
      nsExec::ExecToStack /TIMEOUT=1800000 '"$INSTDIR\${APP_EXECUTABLE_FILENAME}" --prepare-uninstall'
    ${Else}
      nsExec::ExecToStack /TIMEOUT=1800000 '"$INSTDIR\${APP_EXECUTABLE_FILENAME}" --prepare-uninstall "--oc-state-root=$R2"'
    ${EndIf}
    Pop $R0
    Pop $R1
    ${If} $R0 != 0
      DetailPrint "OC could not verify safe cleanup. Product files and recovery data were retained."
      MessageBox MB_OK|MB_ICONSTOP "OC could not verify safe cleanup. Open OC, reconnect if needed, and prepare uninstall again. Product files and recovery data were retained." /SD IDOK
      SetErrorLevel 1
      Quit
    ${EndIf}
    DetailPrint "OC owned services stopped; user data preserved."
    ReadRegStr $R5 SHCTX "${OC_SCHEME_KEY}\shell\open\command" ""
    ${If} $R5 == '"$INSTDIR\${APP_EXECUTABLE_FILENAME}" -- "%1"'
      DeleteRegKey SHCTX "${OC_SCHEME_KEY}"
    ${EndIf}
  ${EndIf}
!macroend
