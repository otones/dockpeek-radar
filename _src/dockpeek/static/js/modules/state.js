export const state = {
  allContainersData: [],
  allServersData: [],
  serverStatusCache: {
    data: null,
    timestamp: 0,
    ttl: 30000
  },
  filteredAndSortedContainers: [],
  swarmServers: [],
  pruneInfoCache: null,
  currentSortColumn: "name",
  currentSortDirection: "asc",
  currentServerFilter: "all",
  isDataLoaded: false,
  isCheckingForUpdates: false,
  updateCheckController: null,
  columnOrder: ['name', 'stack', 'category', 'function', 'server', 'ports', 'traefik', 'image', 'tags', 'status', 'logs'],
  columnVisibility: {
    name: true,
    category: true,
    function: true,
    server: true,
    stack: true,
    image: true,
    tags: true,
    status: true,
    ports: true,
    traefik: true,
    logs: true
  }
};
