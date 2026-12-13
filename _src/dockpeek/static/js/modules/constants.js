export const UPTIME_UNITS = [
  { name: '年', divisor: 365 * 24 * 60 },
  { name: '个月', divisor: 30 * 24 * 60 },
  { name: '周', divisor: 7 * 24 * 60 },
  { name: '天', divisor: 24 * 60 },
  { name: '小时', divisor: 60 },
  { name: '分钟', divisor: 1 }
];

export const STATUS_CLASSES = {
  running: 'status-running',
  healthy: 'status-healthy',
  unhealthy: 'status-unhealthy',
  starting: 'status-starting',
  exited: 'status-exited',
  paused: 'status-paused',
  restarting: 'status-restarting',
  removing: 'status-removing',
  dead: 'status-dead',
  created: 'status-created'
};

export const EXIT_CODE_MESSAGES = {
  0: '正常退出',
  1: '应用通用错误',
  2: 'shell 命令用法错误',
  125: 'Docker 守护进程错误',
  126: '容器命令不可执行',
  127: '容器命令不存在',
  128: '退出参数无效',
  130: 'SIGINT - 被中断',
  134: 'SIGABRT - 已中止',
  137: 'SIGKILL - 被强杀',
  139: 'SIGSEGV - 段错误',
  143: 'SIGTERM - 被终止'
};

export const COLUMN_MAPPINGS = {
  name: { selector: '[data-sort-column="name"]', cellClass: 'table-cell-name' },
  server: { selector: '.server-column', cellClass: 'table-cell-server' },
  stack: { selector: '[data-sort-column="stack"]', cellClass: 'table-cell-stack' },
  category: { selector: '.table-cell-category', cellClass: 'table-cell-category' },
  function: { selector: '.table-cell-function', cellClass: 'table-cell-function' },
  image: { selector: '[data-sort-column="image"]', cellClass: 'table-cell-image' },
  tags: { selector: '[data-sort-column="tags"]', cellClass: 'table-cell-tags' },
  status: { selector: '[data-sort-column="status"]', cellClass: 'table-cell-status' },
  ports: { selector: '[data-sort-column="ports"]', cellClass: 'table-cell-ports' },
  traefik: { selector: '.traefik-column', cellClass: 'table-cell-traefik' },
  logs: { selector: '[data-sort-column="logs"]', cellClass: 'table-cell-logs' }
};
