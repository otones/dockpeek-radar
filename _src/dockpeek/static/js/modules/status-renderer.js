import { STATUS_CLASSES, EXIT_CODE_MESSAGES } from './constants.js';
import { calculateUptime } from './uptime.js';

// 状态值来自 docker.sock，界面统一用中文显示；class 判断仍用原始值
const STATUS_TEXT = {
  running: '运行中',
  healthy: '健康',
  unhealthy: '不健康',
  starting: '启动中',
  paused: '已暂停',
  restarting: '重启中',
  removing: '删除中',
  dead: '已停止',
  created: '已创建',
  exited: '已退出',
  inactive: '未启用'
};

function localizeStatus(raw) {
  if (!raw) return raw;
  const m = String(raw).match(/^([a-z ]+)(.*)$/i);
  if (!m) return raw;
  const base = STATUS_TEXT[m[1].trim().toLowerCase()];
  return base ? base + m[2] : raw;
}

export function renderStatus(container) {
  const span = document.createElement('span');
  span.textContent = localizeStatus(container.status);

  if (container.exit_code != null) {
    span.setAttribute('data-tooltip', getExitCodeTooltip(container.exit_code));
  } else {
    span.setAttribute('data-tooltip', getStatusTooltip(container));
  }

  return { span, className: getStatusClass(container) };
}

function getExitCodeTooltip(exitCode) {
  const message = EXIT_CODE_MESSAGES[exitCode];
  return message ? `退出码 ${exitCode}（${message}）` : `退出码 ${exitCode}`;
}

function getStatusTooltip(container) {
  const uptime = calculateUptime(container.started_at);
  const baseMessages = {
    running: '容器运行中',
    healthy: '健康检查通过',
    unhealthy: '健康检查失败',
    starting: '容器启动中',
    paused: '容器已暂停',
    restarting: '容器重启中',
    removing: '容器正在删除',
    dead: '容器已停止（无法重启）',
    created: '容器已创建但未启动'
  };

  let message = baseMessages[container.status] || `容器状态：${container.status}`;

  if (uptime) {
    if (container.status === 'starting') {
      message += `（已启动 ${uptime}）`;
    } else if (container.status === 'paused') {
      message += `（此前运行 ${uptime}）`;
    } else if (['running', 'healthy', 'unhealthy'].includes(container.status)) {
      message += `（已运行 ${uptime}）`;
    }
  }

  return message;
}

function getStatusClass(container) {
  const swarmMatch = container.status?.match(/^running \((\d+)\/(\d+)\)$/);
  if (swarmMatch) {
    const [, running, desired] = swarmMatch.map(Number);
    return running === desired ? STATUS_CLASSES.running : STATUS_CLASSES.unhealthy;
  }

  if (container.status?.includes('exited')) return STATUS_CLASSES.exited;
  if (container.status?.includes('health unknown')) return STATUS_CLASSES.running;

  return STATUS_CLASSES[container.status] || 'status-unknown';
}
