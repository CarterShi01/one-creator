import {
  BarsIcon,
  CogIcon,
  FolderOpenIcon,
  HomeAltIcon,
  RobotIcon,
  TasksIcon,
  SignOutAltIcon,
  UserCircleIcon,
  UsersIcon,
  WifiIcon,
} from "@patternfly/react-icons";

export type NavigationIconName = "today" | "agent" | "projects" | "team" | "work" | "system" | "menu" | "account" | "logout" | "online";

const icons = {
  today: HomeAltIcon,
  agent: RobotIcon,
  projects: FolderOpenIcon,
  team: UsersIcon,
  work: TasksIcon,
  system: CogIcon,
  menu: BarsIcon,
  account: UserCircleIcon,
  logout: SignOutAltIcon,
  online: WifiIcon,
} as const;

export function NavigationIcon({ name }: { readonly name: NavigationIconName }) {
  const Icon = icons[name];
  return <Icon aria-hidden />;
}
