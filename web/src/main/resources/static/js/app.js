/**
 * open-rec web demo.
 *
 * Four tabs render item cards; every interaction is pushed back to rec-server through the backend,
 * which calls the java sdk. Reload "猜你喜欢" after clicking a few cards and the result set moves,
 * because click history is what userTrigger reads to build its triggers.
 */
(function () {
  'use strict';

  var TAB_LABEL = {
    guess: '猜你喜欢',
    hot: '热门推荐',
    new: '新品推荐'
  };

  /** behaviours the DAG actually consumes; the rest are stored but inert */
  var AFFECTING = ['click', 'expose', 'dislike'];

  var state = {
    tab: 'guess',
    userId: 'user_0',
    scene: 'scene_0',
    experiment: null,
    sequence: 0,
    catalog: [],
    pageSize: 12,
    detailItem: null,
    /** ids from the previous load of this tab, used to mark what changed */
    previousIds: {},
    exposureMode: 'server',
    observer: null
  };

  var el = {
    userId: document.getElementById('userId'),
    scene: document.getElementById('scene'),
    experiment: document.getElementById('experiment'),
    reload: document.getElementById('reload'),
    reset: document.getElementById('reset'),
    resetDislike: document.getElementById('resetDislike'),
    tabs: document.getElementById('tabs'),
    source: document.getElementById('source'),
    note: document.getElementById('note'),
    grid: document.getElementById('grid'),
    detail: document.getElementById('detail'),
    detailBack: document.getElementById('detailBack'),
    detailEntity: document.getElementById('detailEntity'),
    relatedGrid: document.getElementById('relatedGrid'),
    relatedEmpty: document.getElementById('relatedEmpty'),
    empty: document.getElementById('empty'),
    toast: document.getElementById('toast')
  };

  // ---------------------------------------------------------------- helpers

  function toast(message, isError) {
    el.toast.textContent = message;
    el.toast.className = 'toast show' + (isError ? ' err' : '');
    clearTimeout(toast.timer);
    toast.timer = setTimeout(function () {
      el.toast.className = 'toast';
    }, 2600);
  }

  function getJson(url) {
    return fetch(url).then(function (res) {
      if (!res.ok) throw new Error('HTTP ' + res.status);
      return res.json();
    });
  }

  function postJson(url, body) {
    return fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {})
    }).then(function (res) {
      if (!res.ok) throw new Error('HTTP ' + res.status);
      return res.json();
    });
  }

  function escapeHtml(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (char) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char];
    });
  }

  // ---------------------------------------------------------------- counters

  function renderCounters(counters) {
    if (!counters) return;
    Object.keys(counters).forEach(function (type) {
      var node = document.querySelector('.counter[data-type="' + type + '"]');
      if (!node) return;

      var bold = node.querySelector('b');
      var previous = bold.textContent;
      var next = String(counters[type]);
      bold.textContent = next;

      if (AFFECTING.indexOf(type) >= 0) node.classList.add('live');
      if (previous !== '-' && previous !== next) {
        node.classList.remove('bump');
        // force a reflow so the animation restarts on repeated increments
        void node.offsetWidth;
        node.classList.add('bump');
      }
    });
  }

  function refreshCounters() {
    getJson('/api/state?userId=' + encodeURIComponent(state.userId) +
            '&scene=' + encodeURIComponent(state.scene))
      .then(function (data) { renderCounters(data.counters); })
      .catch(function () { /* counters are informational, never block the page */ });
  }

  // ---------------------------------------------------------------- feedback

  // Capture the list and identity on the card. A late callback must never borrow a new list.
  function attachList(data) {
    (data.items || []).forEach(function (item) {
      item.list = { context: data.context || {}, user: data.userId, scene: data.scene };
    });
  }

  function attribution(item, source) {
    var ctx = item.list.context;
    if (!ctx.traceId) return null;
    var bytes = crypto.getRandomValues(new Uint8Array(16));
    return {
      eventId: Array.from(bytes, function (b) { return b.toString(16).padStart(2, '0'); }).join(''),
      traceId: ctx.traceId, requestId: ctx.requestId, position: item.position,
      source: source, time: Math.floor(Date.now() / 1000)
    };
  }

  function sendFeedback(url, payload) {
    // Retry the same event identity, timestamp and position on transport failure.
    return postJson(url, payload).catch(function () { return postJson(url, payload); })
      .then(function (data) {
        if (!data.ok) throw new Error(data.error || '上报未确认');
        if (state.userId === payload.userId && state.scene === payload.scene) renderCounters(data.counters);
        return data;
      }).catch(function (err) { toast('上报失败: ' + err.message, true); });
  }

  function report(item, type, value) {
    if (item.list.context.source === 'preview') return Promise.resolve();
    return sendFeedback('/api/feedback', {
      userId: item.list.user, scene: item.list.scene, itemId: item.id,
      type: type, value: value, attribution: attribution(item, 'web')
    });
  }

  var queue = new Map();
  function expose(node, reason) {
    var item = node.entryItem, list = item.list;
    if (node.exposed || document.hidden || !node.isConnected || list.context.source === 'preview' ||
        (state.exposureMode !== 'viewport' && list.context.source !== 'experiment')) return;
    node.exposed = true;
    var key = list.context.traceId || [list.user, list.scene, state.sequence].join('/');
    if (!queue.has(key)) {
      queue.set(key, []);
      setTimeout(function () {
        var batch = queue.get(key);
        queue.delete(key);
        sendFeedback('/api/feedback/batch', {
          userId: list.user, scene: list.scene, type: 'expose',
          itemIds: batch.map(function (v) { return v.id; }),
          attributions: batch.map(function (v) { return v.attribution; })
        });
      }, 0);
    }
    queue.get(key).push({id: item.id, attribution: attribution(item, reason)});
  }

  var visible = new Set();
  function finishView(node) {
    clearTimeout(node.viewTimer);
    if (!visible.delete(node)) return;
    var seconds = Math.floor((Date.now() - node.since) / 1000);
    if (seconds > 0) report(node.entryItem, 'stay', String(seconds));
  }

  function setupObserver() {
    flushStay();
    if (!('IntersectionObserver' in window)) return null;
    var observer = new IntersectionObserver(function (entries) {
      if (observer !== state.observer || document.hidden) return;
      entries.forEach(function (entry) {
        var node = entry.target;
        if (!entry.isIntersecting || entry.intersectionRatio < 0.5) {
          finishView(node);
        } else if (!visible.has(node)) {
          visible.add(node);
          node.since = Date.now();
          node.viewTimer = setTimeout(function () { expose(node, 'viewport'); }, 1000);
        }
      });
    }, { threshold: 0.5 });
    state.observer = observer;
    return observer;
  }

  function flushStay() {
    if (state.observer) state.observer.disconnect();
    state.observer = null;
    visible.forEach(finishView);
  }

  // ---------------------------------------------------------------- rendering

  /** colour per recall channel, so a glance at the grid shows the mix */
  var CHANNEL_CLASS = {
    item_cf_i2i: 'badge-i2i',
    content_i2i: 'badge-i2i',
    user_cf_u2i: 'badge-i2i',
    item_seq_emb: 'badge-embedding',
    hot: 'badge-hot',
    new: 'badge-fresh'
  };

  /**
   * score is what the list is ordered by; meta carries the breakdown behind it, e.g.
   * "recall=item_cf_i2i:0.1700,hot:1.0000; rank=0.7700". Multi-channel items list all of
   * them, because whether channels agree is exactly what you need when tuning the strategy. A dash
   * marks a stage that did not run, as opposed to one that scored 0.
   */
  function scoreBreakdown(item) {
    var html = '<div class="card-score">score ' + Number(item.score).toFixed(4) + '</div>';
    if (item.meta) {
      html += '<div class="card-meta" title="点击可选中复制">' + item.meta + '</div>';
    }
    return html;
  }

  /** how many channels recalled this item, for the multi-hit badge */
  function channelCount(item) {
    return item.recallScores ? Object.keys(item.recallScores).length : (item.recallFrom ? 1 : 0);
  }

  function itemTags(item) {
    if (Array.isArray(item.tags)) return item.tags.filter(Boolean);
    return String(item.tags || '').split(/[,|]/).map(function (tag) {
      return tag.trim().replace(/^[\[\]"']+|[\[\]"']+$/g, '');
    }).filter(Boolean);
  }

  function dislikeValue(item, scope) {
    if (scope === 'id') return { id: item.id };
    if (scope === 'category' && item.category) return { category: item.category };
    if (scope === 'tags' && itemTags(item).length) return { tags: itemTags(item) };
    return null;
  }

  function card(item, isNew) {
    var node = document.createElement('div');
    node.className = 'card' + (item.resolved ? '' : ' unresolved');
    node.dataset.itemId = item.id;
    node.entryItem = item;

    var badges = '<div class="card-badges">';
    if (item.recallFrom) {
      var hits = channelCount(item);
      badges += '<span class="badge ' + (CHANNEL_CLASS[item.recallFrom] || '') + '">' +
                item.recallFrom + (hits > 1 ? ' +' + (hits - 1) : '') + '</span>';
    }
    if (isNew) badges += '<span class="badge badge-new">NEW</span>';
    badges += '</div>';

    var fields = '';
    if (item.resolved) {
      fields =
        '<div class="card-fields">' +
        '<div><span>类目</span> ' + (item.category || '-') + '</div>' +
        '<div><span>标签</span> ' + (item.tags || '-') + '</div>' +
        '<div><span>场景</span> ' + (item.scene || '-') + '</div>' +
        '</div>';
    } else {
      fields = '<div class="card-fields"><div class="dim">召回表里有这个 id，但 Redis 中没有对应的 item</div></div>';
    }

    node.innerHTML =
      badges +
      '<div class="card-title">' + escapeHtml(item.id) + '</div>' +
      fields +
      scoreBreakdown(item) +
      '<div class="card-actions">' +
      '<button data-act="collect">收藏</button>' +
      '<button data-act="buy">购买</button>' +
      '<span class="feedback-wrap"><button data-act="feedback">负反馈</button>' +
      '<span class="feedback-menu hidden">' +
      '<button data-act="dislike-id">不喜欢商品</button>' +
      '<button data-act="dislike-category"' + (!item.category ? ' disabled' : '') + '>屏蔽类目</button>' +
      '<button data-act="dislike-tags"' + (!itemTags(item).length ? ' disabled' : '') + '>屏蔽标签</button>' +
      '</span></span>' +
      '</div>';

    if (item.list.context.source === 'preview') {
      node.querySelector('.card-actions').remove();
      return node;
    }
    // clicking the card body is the click behaviour; buttons handle themselves
    node.addEventListener('click', function (event) {
      if (event.target.closest('.card-actions')) return;
      node.classList.add('clicked');
      var box = node.getBoundingClientRect();
      var height = Math.min(box.bottom, innerHeight) - Math.max(box.top, 0);
      var width = Math.min(box.right, innerWidth) - Math.max(box.left, 0);
      if (width > 0 && height > 0 && width * height >= box.width * box.height / 2) expose(node, 'early-click');
      var seq = state.sequence;
      report(item, 'click').then(function () {
        if (seq === state.sequence && node.isConnected) openDetail(item);
      });
    });

    node.querySelectorAll('.card-actions button').forEach(function (button) {
      button.addEventListener('click', function (event) {
        event.stopPropagation();
        var act = button.dataset.act;

        if (act === 'feedback') {
          var menu = button.parentNode.querySelector('.feedback-menu');
          document.querySelectorAll('.feedback-menu').forEach(function (other) {
            if (other !== menu) other.classList.add('hidden');
          });
          menu.classList.toggle('hidden');
          return;
        }

        if (act.indexOf('dislike-') === 0) {
          var scope = act.substring('dislike-'.length);
          var value = dislikeValue(item, scope);
          if (!value) return;
          report(item, 'dislike', JSON.stringify(value)).then(function (data) {
            if (!data || !data.ok) return;
            button.classList.add('done');
            node.classList.add('disliked');
            button.closest('.feedback-menu').classList.add('hidden');
            var scopeName = scope === 'id' ? item.id
              : scope === 'category' ? item.category : itemTags(item).join(', ');
            toast('已提交负反馈：' + scopeName + '。cluster 写入异步，稍后重新加载可验证过滤');
            setTimeout(refreshCounters, 1500);
          });
          return;
        }

        report(item, act).then(function () {
          button.classList.add('done');
          toast('已记录 ' + act + '（仅存储，不影响推荐）');
        });
      });
    });

    return node;
  }

  function render(data) {
    attachList(data);
    var ctx = data.context || {};
    var decision = document.getElementById('decision');
    decision.classList.toggle('preview', ctx.source === 'preview');
    decision.textContent = state.tab !== 'guess' ? '此入口不参与猜你喜欢实验' :
      (ctx.source === 'preview' ? '指定体验 · 只读，不计入报表' : '跟随线上') +
      (ctx.ab_id ? ' · ' + ctx.ab_id + ' / r' + ctx.revision + ' / ' + ctx.group_id : ' · 未入组') +
      (ctx.runtime ? ' · ' + ctx.runtime + ' @ ' + ctx.graphVersion : '');
    el.grid.innerHTML = '';
    el.source.textContent = data.source ? '数据来源: ' + data.source : '';
    el.note.textContent = data.note || '';

    var items = data.items || [];
    if (data.error) {
      el.empty.textContent = data.error;
      el.empty.classList.remove('hidden');
      return;
    }

    if (!items.length) {
      el.empty.innerHTML = emptyMessage(data);
      el.empty.classList.remove('hidden');
      return;
    }
    el.empty.classList.add('hidden');

    var previous = state.previousIds[state.tab];
    var observer = setupObserver();

    items.forEach(function (item) {
      // only mark movement once there is a baseline to compare against
      var isNew = !!previous && previous.indexOf(item.id) < 0;
      var node = card(item, isNew);
      el.grid.appendChild(node);
      if (observer) observer.observe(node);
    });

    state.previousIds[state.tab] = items.map(function (item) { return item.id; });
  }

  function detailValue(value) {
    if (value == null || value === '') return '-';
    if (typeof value === 'object') return JSON.stringify(value, null, 2);
    return String(value);
  }

  function openDetail(item) {
    flushStay();
    state.detailItem = item;
    el.grid.classList.add('hidden');
    el.empty.classList.add('hidden');
    el.detail.classList.remove('hidden');
    el.detailEntity.innerHTML =
      '<h2>' + escapeHtml(item.title || item.id) + '</h2>' +
      '<div class="entity-fields">' + [
        ['id', item.id], ['title', item.title], ['category', item.category],
        ['tags', item.tags], ['scene', item.scene], ['weight', item.weight],
        ['status', item.status], ['pubTime', item.pubTime],
        ['modifyTime', item.modifyTime], ['expireTime', item.expireTime],
        ['extFields', item.extFields]
      ].map(function (field) {
        return '<div class="entity-row"><span>' + field[0] + '</span><pre>' +
          escapeHtml(detailValue(field[1])) + '</pre></div>';
      }).join('') + '</div>';

    el.relatedGrid.innerHTML = '';
    el.relatedEmpty.textContent = '相关推荐加载中…';
    el.relatedEmpty.classList.remove('hidden');
    var url = '/api/tab/related?scene=' + encodeURIComponent(state.scene) +
      '&userId=' + encodeURIComponent(state.userId) +
      '&size=' + state.pageSize +
      '&itemId=' + encodeURIComponent(item.id);
    getJson(url).then(function (data) {
      if (state.detailItem !== item) return;
      attachList(data);
      var items = data.items || [];
      el.relatedEmpty.classList.toggle('hidden', items.length > 0);
      if (!items.length) el.relatedEmpty.textContent = data.error || '暂无相关推荐';
      var observer = setupObserver();
      items.forEach(function (related) {
        var node = card(related, false);
        el.relatedGrid.appendChild(node);
        if (observer) observer.observe(node);
      });
    }).catch(function (err) {
      el.relatedEmpty.textContent = '相关推荐加载失败: ' + err.message;
    });
  }

  function emptyMessage(data) {
    if (state.tab === 'guess' && state.experiment) return '指定体验暂无候选，请更换用户或选择其他实验。';
    if (state.tab === 'guess') {
      return '没有候选了。<br>每次推荐都会写入曝光记录，24 小时内曝光过的物品会被过滤掉 —— ' +
             '点右上角「重置曝光」即可恢复。';
    }
    return '这个场景下没有数据，确认 openrec/init 已经加载过 ' + state.scene + ' 的数据。';
  }

  // ---------------------------------------------------------------- loading

  function load() {
    flushStay();
    state.detailItem = null;
    var seq = ++state.sequence;
    var plan = state.tab === 'guess' && state.experiment;
    el.experiment.disabled = state.tab !== 'guess' || !state.catalog.length;
    el.reset.disabled = el.resetDislike.disabled = !!plan;
    document.getElementById('groupControl').hidden = !plan;
    document.getElementById('decision').textContent = plan ? '正在加载指定体验…' : '正在加载…';

    var url = '/api/tab/' + state.tab +
              '?scene=' + encodeURIComponent(state.scene) +
              '&userId=' + encodeURIComponent(state.userId) +
              '&size=' + state.pageSize;
    if (plan) {
      url += '&ab_id=' + encodeURIComponent(plan.ab_id) + '&revision=' + plan.revision;
      var group = document.getElementById('group').value;
      if (group) url += '&group_id=' + group;
    }

    el.grid.innerHTML = '';
    el.grid.classList.remove('hidden');
    el.detail.classList.add('hidden');
    el.empty.textContent = '加载中…';
    el.empty.classList.remove('hidden');

    getJson(url)
      .then(function (data) { if (seq === state.sequence) render(data); })
      .catch(function (err) {
        if (seq !== state.sequence) return;
        document.getElementById('decision').textContent = plan ? '指定体验不可用，请重新选择或跟随线上' : '请求失败';
        if (plan) refreshPlans();
        el.empty.textContent = '加载失败: ' + err.message + '，确认 rec-server 与 Redis 是否在运行';
        el.empty.classList.remove('hidden');
      });

    refreshCounters();
  }

  function switchTab(tab) {
    state.tab = tab;
    state.detailItem = null;
    Array.prototype.forEach.call(el.tabs.children, function (button) {
      button.classList.toggle('active', button.dataset.tab === tab);
    });
    load();
  }

  // ---------------------------------------------------------------- wiring

  el.tabs.addEventListener('click', function (event) {
    var button = event.target.closest('.tab');
    if (button) switchTab(button.dataset.tab);
  });

  el.reload.addEventListener('click', load);

  el.detailBack.addEventListener('click', function () {
    state.detailItem = null;
    load();
  });

  var refreshId = 0;
  function refreshPlans() {
    var id = ++refreshId;
    return getJson('/api/experiments').catch(function () { return {available: false}; }).then(function (data) {
      if (id !== refreshId) return;
      state.catalog = data.activeExperiments || [];
      el.experiment.replaceChildren();
      document.getElementById('catalogStatus').textContent = !data.available
        ? '暂时无法获取实验' : state.catalog.length ? '' : '暂无生效实验';
      state.catalog.forEach(function (plan) {
        var option = new Option(plan.name + ' · ' + plan.ab_id + ' · ' + plan.scene, plan.ab_id);
        el.experiment.add(option);
      });
      el.experiment.disabled = !state.catalog.length || state.tab !== 'guess';
      el.experiment.selectedIndex = state.catalog.findIndex(function (p) {
        return state.experiment && p.ab_id === state.experiment.ab_id && p.revision === state.experiment.revision;
      });
      el.experiment.title = !data.available ? '实验目录暂不可用' : state.catalog.length ? '选择指定体验' : '暂无生效实验';
      if (state.experiment && el.experiment.selectedIndex < 0 && state.tab === 'guess') {
        flushStay();
        state.sequence++;
        el.grid.replaceChildren();
        document.getElementById('decision').textContent = '原体验版本不可用，请重新选择或跟随线上';
      }
    });
  }

  function selectPlan(plan) {
    state.experiment = plan;
    el.experiment.value = plan ? plan.ab_id : '';
    document.getElementById('group').value = '';
    if (plan && plan.scene !== state.scene) {
      if (!Array.from(el.scene.options).some(function (o) { return o.value === plan.scene; }))
        el.scene.add(new Option(plan.scene, plan.scene));
      state.scene = el.scene.value = plan.scene;
    }
    state.previousIds = {};
    switchTab('guess');
  }
  el.experiment.addEventListener('change', function () { selectPlan(state.catalog[el.experiment.selectedIndex]); });
  document.getElementById('follow').addEventListener('click', function () { selectPlan(null); });
  document.getElementById('group').addEventListener('change', load);
  el.experiment.addEventListener('focus', refreshPlans);
  window.addEventListener('focus', refreshPlans);
  setInterval(function () { if (!document.hidden) refreshPlans(); }, 30000);

  document.addEventListener('click', function (event) {
    if (!event.target.closest('.feedback-wrap')) {
      document.querySelectorAll('.feedback-menu').forEach(function (menu) {
        menu.classList.add('hidden');
      });
    }
  });

  el.userId.addEventListener('change', function () {
    state.userId = el.userId.value.trim() || 'user_0';
    el.userId.value = state.userId;
    state.previousIds = {};      // a different user has an unrelated baseline
    load();
  });

  el.scene.addEventListener('change', function () {
    state.scene = el.scene.value;
    refreshPlans();
    state.experiment = null;
    el.experiment.selectedIndex = -1;
    state.previousIds = {};
    load();
  });

  el.reset.addEventListener('click', function () {
    postJson('/api/reset', { userId: state.userId, scene: state.scene })
      .then(function (data) {
        renderCounters(data.counters);
        toast('已清除曝光记录，候选池恢复');
        state.previousIds = {};
        load();
      })
      .catch(function (err) { toast('重置失败: ' + err.message, true); });
  });

  el.resetDislike.addEventListener('click', function () {
    postJson('/api/reset/dislike', { userId: state.userId, scene: state.scene })
      .then(function (data) {
        renderCounters(data.counters);
        toast('已清除当前用户和场景的负反馈规则');
        state.previousIds = {};
        load();
      })
      .catch(function (err) { toast('重置负反馈失败: ' + err.message, true); });
  });

  // dwell time for whatever is still on screen when the page goes away
  window.addEventListener('beforeunload', flushStay);
  document.addEventListener('visibilitychange', function () {
    if (document.hidden) flushStay();
    else {
      var observer = setupObserver();
      if (observer) (state.detailItem ? el.relatedGrid : el.grid).querySelectorAll('.card')
        .forEach(function (node) { observer.observe(node); });
    }
  });

  // ---------------------------------------------------------------- boot

  getJson('/api/config')
    .then(function (cfg) {
      state.userId = cfg.userId || state.userId;
      state.scene = cfg.scene || state.scene;
      state.pageSize = cfg.pageSize || state.pageSize;
      state.exposureMode = cfg.exposureMode || state.exposureMode;
      if (cfg.affectingBehaviours && cfg.affectingBehaviours.length) {
        AFFECTING = cfg.affectingBehaviours;
      }

      el.userId.value = state.userId;
      (cfg.scenes || [state.scene]).forEach(function (scene) {
        var option = document.createElement('option');
        option.value = scene;
        option.textContent = scene;
        option.selected = scene === state.scene;
        el.scene.appendChild(option);
      });
      return refreshPlans();
    })
    .catch(function () {
      // backend defaults unavailable: fall back to the values already in the markup
      var option = document.createElement('option');
      option.value = state.scene;
      option.textContent = state.scene;
      el.scene.appendChild(option);
    })
    .then(function () { switchTab('guess'); });
})();
