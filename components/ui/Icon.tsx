import {
  Armchair, ArrowRight, ArrowUpDown, AtSign, Award, Ban, Bell, BellDot, Briefcase, Building2, CalendarCheck,
  CalendarDays, Check, ChevronDown, ChevronLeft, ChevronRight, ChevronUp, ChartColumn, ChartLine, Circle,
  CircleAlert, CircleCheck, CircleHelp, CircleUser, CircleX, ClipboardCheck, Clock, CloudUpload, Download,
  Ellipsis, EllipsisVertical, ExternalLink, Eye, FileText, FileUp, FolderOpen, Globe, GraduationCap, Heart,
  History, Hourglass, IdCard, Inbox, Info, Keyboard, Landmark, Languages, LayoutDashboard, Link, Lock, LogOut,
  Mail, MapPin, MessageSquare, MessageSquareText, Mic, Monitor, Moon, Palette, Pencil, Phone, Plus, Printer,
  QrCode, ReceiptText, ArrowLeft, ArrowUpRight, Calendar, Funnel, GripVertical, Image, Menu, Minus, RefreshCw, LoaderCircle, CircleDot, Bookmark, Rows3, ScanQrCode, Search, Settings, Share2, Sun, Ticket, Trash2, TriangleAlert, Type,
  Undo2, Unlink, Upload, User, UserCheck, UserPlus, Users, BadgeCheck, X, type LucideIcon, type LucideProps,
} from 'lucide-react';

import { cn } from '@/lib/utils';

// UI rules v3, 11B (Ivan, 2026-12-02): one icon family, lucide, stroke 1.5 (svg.lucide in globals.css).
// Call sites keep passing the old Material glyph name, so data tables (`icon: 'event'`) stay as they are.
// A name missing from this map falls back to the Material glyph and warns once in development; the
// Material font goes only when that warning has stopped firing everywhere.
const MAP: Record<string, LucideIcon> = {
  account_balance: Landmark, account_circle: CircleUser, add: Plus, alternate_email: AtSign, analytics: ChartColumn,
  apartment: Building2, arrow_forward: ArrowRight, badge: IdCard, block: Ban, call: Phone, cancel: CircleX,
  chat: MessageSquare, check: Check, check_circle: CircleCheck, chevron_left: ChevronLeft, chevron_right: ChevronRight,
  close: X, cloud_upload: CloudUpload, computer: Monitor, confirmation_number: Ticket, dark_mode: Moon,
  dashboard: LayoutDashboard, delete: Trash2, description: FileText, download: Download, edit: Pencil,
  error: CircleAlert, event: CalendarDays, event_available: CalendarCheck, event_note: CalendarDays,
  event_seat: Armchair, expand_less: ChevronUp, expand_more: ChevronDown, fact_check: ClipboardCheck,
  favorite: Heart, folder_open: FolderOpen, format_size: Type, group: Users, group_add: UserPlus, groups: Users,
  help: CircleHelp, help_outline: CircleHelp, history: History, hourglass_empty: Hourglass, how_to_reg: UserCheck,
  inbox: Inbox, info: Info, insights: ChartLine, keyboard: Keyboard, light_mode: Sun, link: Link, link_off: Unlink,
  location_on: MapPin, lock: Lock, logout: LogOut, mail: Mail, mark_email_unread: Mail, mic: Mic, more_horiz: Ellipsis,
  more_vert: EllipsisVertical, notifications: Bell, notifications_unread: BellDot, open_in_new: ExternalLink,
  palette: Palette, person: User, person_add: UserPlus, print: Printer, priority_high: CircleAlert, public: Globe,
  publish: Upload, qr_code_2: QrCode, qr_code_scanner: ScanQrCode, quiz: CircleHelp, radio_button_unchecked: Circle,
  refresh: RefreshCw, restore_from_trash: Undo2, reviews: MessageSquareText, schedule: Clock, school: GraduationCap,
  search: Search, settings: Settings, share: Share2, swap_vert: ArrowUpDown, text_decrease: Type, text_format: Type,
  text_increase: Type, translate: Languages, travel_explore: Globe, upload_file: FileUp, verified: BadgeCheck,
  progress_activity: LoaderCircle, radio_button_checked: CircleDot, bookmark: Bookmark,
  arrow_back: ArrowLeft, arrow_outward: ArrowUpRight, calendar_month: CalendarDays, calendar_today: Calendar,
  drag_indicator: GripVertical, filter_alt: Funnel, image: Image, menu: Menu, remove: Minus,
  receipt_long: ReceiptText,
  view_agenda: Rows3, visibility: Eye, warning: TriangleAlert, work: Briefcase, workspace_premium: Award,
};

const warned = new Set<string>();

type IconProps = Omit<LucideProps, 'children' | 'name' | 'ref'> & { name: string; title?: string };

/** Unsized icons are 1.5rem, the old Material default; any `text-…` size class on the call site overrides it. A `title` or `aria-label` makes the icon a labelled image instead of hiding it. */
export function Icon({ name, className, title, ...rest }: IconProps) {
  const Glyph = MAP[name];
  if (!Glyph) {
    if (process.env.NODE_ENV !== 'production' && !warned.has(name)) {
      warned.add(name);
      console.warn(`Icon: no lucide mapping for "${name}", rendering the Material glyph`);
    }
    return <span aria-hidden="true" data-icon={name} title={title} {...(rest as object)} className={cn('material-symbols-outlined', className)}>{name}</span>;
  }
  const labelled = Boolean(title || rest['aria-label']);
  return (
    <Glyph aria-hidden={labelled ? undefined : 'true'} data-icon={name} {...rest} className={cn('inline-block size-[1em] shrink-0 text-[calc(1.5rem*var(--text-scale))]', className)}>
      {title ? <title>{title}</title> : null}
    </Glyph>
  );
}
