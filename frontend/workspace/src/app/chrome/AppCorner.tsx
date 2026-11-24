import { NavigationIcon } from "@/ui/enterprise";
import { getPlatformBridge } from "@/platform/runtime";
import { useAppUpdateReady } from "./app-update";
import { APP_SETTINGS_HREF, openAppSettings } from "./app-pages";
import "./host-mark.css";

/**
 * The bottom left corner: this application. 应用设置 (with a mark once an
 * update waits for a restart) and 帮助与文档. A browser offers 外观 instead.
 */
export function AppCorner({ handbookHref, current, collapsed = false }: {
  readonly handbookHref: string;
  readonly current: boolean;
  readonly collapsed?: boolean;
}) {
  const ready = useAppUpdateReady();
  const label = getPlatformBridge().desktop ? "应用设置" : "外观";
  return <div className="oc-app-corner" data-collapsed={collapsed || undefined}>
    <a href={APP_SETTINGS_HREF} aria-current={current ? "page" : undefined} title={label}
      onClick={(event) => { if (event.button === 0 && !event.metaKey && !event.ctrlKey) { event.preventDefault(); openAppSettings(ready ? "updates" : undefined); } }}>
      <NavigationIcon name="settings" /><span>{label}</span>
      {ready ? <b className="oc-app-corner__badge" title="OC 应用更新已准备好，重启即可">有更新</b> : null}
    </a>
    <a href={handbookHref} title="帮助与文档"><NavigationIcon name="help" /><span>帮助与文档</span></a>
  </div>;
}
