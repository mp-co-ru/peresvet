import json
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DASHBOARD_PATH = ROOT / "src/grafana/configurator/Configurator.json"
CODE_VERSION = "20261127-svc-drag"
MENU_LITERAL = (
    '["__copy__","fa-clone","Копировать"],["__sep__","after-copy"],'
    '["__active__","fa-pause","Приостановить узел"],'
    '["__sep__","after-active"],["__goto_tag__","fa-arrow-right","Перейти к тегу"],'
    '["__unlink_tag__","fa-trash-can","Удалить"],["__delete__","fa-trash-can","Удалить узел"]'
)


def _parts():
    dashboard = json.loads(DASHBOARD_PATH.read_text(encoding="utf-8"))
    options = dashboard["panels"][0]["options"]
    return options["css"], options["onRender"]


def _between(javascript, start_mark, end_mark):
    start = javascript.find(start_mark)
    end = javascript.find(end_mark, start + len(start_mark))
    assert start >= 0 and end > start
    return javascript[start:end]


def test_alarm_monitor_is_a_separate_tree_mark_and_uses_the_alarms_api():
    css, javascript = _parts()

    assert f'prsConfiguratorCodeVersion="{CODE_VERSION}"' in javascript
    assert "@keyframes prs-alarm-pulse" in css
    assert "#tree .list-group-item[role=treeitem]>.prs-alarm-pulse{" in css
    assert "#tree .list-group-item[role=treeitem]>.prs-alarm-pulse-gone{background:#ffc400}" in css
    assert "background:#dc3545" in css
    assert "function prsAlarmMarkKind(alarm)" in javascript
    assert "function prsAlarmPlaceDot(row,kind)" in javascript
    place = _between(javascript, "function prsAlarmPlaceDot", "function prsAlarmClearDot")
    assert "prs-alarm-pulse-gone" in place
    assert "В ветке есть активная тревога" in place
    assert "В ветке есть пропавшая неквитированная тревога" in place
    assert 'prsAlarmPlaceDot(row,"active")' in javascript
    assert 'prsAlarmPlaceDot(row,"gone")' in javascript
    assert 'prsAlarmClearDot(row,"active")' in javascript
    assert 'prsAlarmClearDot(row,"gone")' in javascript
    assert 'if("prsAlert"===row.getAttribute("objectClass"))' in place
    assert 'row.querySelector(":scope > .prs-node-own-marks")' in place
    assert 'row.querySelector(":scope > .prs-tree-active-btn")' in place
    assert 'row.querySelector(":scope > .item-icon")' in place
    assert 'after.insertAdjacentElement("afterend",dot)' in place
    assert "function prsAlarmIsTreeRoot(row)" in javascript
    assert "prsTreeRootIds.indexOf(id)" in javascript
    assert "if(prsAlarmIsTreeRoot(row))" in javascript
    assert "Старт:" in javascript
    assert "Финиш:" in javascript
    assert "Квитирование:" in javascript
    assert "function prsAlarmPathLabel(dn)" in javascript
    assert 'path.className="prs-alarm-row-path"' in javascript
    assert 'kept.join("→")' in javascript
    assert "fired: " not in javascript
    assert "prs-problem-menu" not in place
    assert "prs-tree-rollup-dot" not in place
    assert "prs-problem-menu-item" not in place
    assert 'btn.title="Тревоги"' in javascript
    assert "prs-node-menu-label\">Тревоги" in javascript
    assert '{"connectors":1,"methods":1,"schedules":1,"dataStorages":1}[alarmRoot]' in javascript
    sync = _between(javascript, "function prsAlarmSyncNodeMenu", "function prsAlarmRowHit")
    assert "prsUserFolderRootId(row)" in sync
    assert 'row.getAttribute&&"prsMethod"===row.getAttribute("objectClass")' in sync
    assert 'data-tb="__alarms__"' in javascript
    assert 'if("__alarms__"===t)return void prsAlarmOpenList(r)' in javascript
    assert 'prsAlarmUrl("?getChildren=true&fired=false&format=true")' in javascript
    assert "parentId" not in 'prsAlarmUrl("?getChildren=true&fired=false&format=true")'
    assert "if(!on)return void(btn&&btn.remove())" not in javascript
    assert "function prsAlarmListUrl()" in javascript
    assert "prs-alarm-key-parent" in javascript
    assert 'id=\\"prs-alarm-key-parent\\" placeholder=\\"id узла\\" disabled=\\"disabled\\"' in javascript
    assert "prs-alarm-key-fired" in javascript
    assert 'id=\\"button-alarmListKeysToggle\\"' in javascript
    assert 'data-prs-expanded=\\"0\\"' in javascript
    assert "prs-tag-get-key-label" in javascript
    assert "prs-tag-get-key-docs" in javascript
    assert "#prs-alarm-list .prs-tag-get-key-label{gap:.35rem;background-color:#e9ecef}" in css
    assert 'q.append("parentId",parentId)' in javascript
    assert 'q.append("fired","false")' in javascript
    assert 'id=\\"button-alarmListGet\\" title=\\"Читать данные\\" aria-label=\\"Читать данные\\"' in javascript
    assert "Получить данные" not in javascript
    assert "function prsAlarmListOnKey(){prsAlarmListSyncUrl()}" in javascript
    assert "function prsAlarmListLoad()" in javascript
    assert 'getBtn.addEventListener("click",function(){prsAlarmListLoad()})' in javascript
    assert "prsAlarmMonitorTick();prsAlarmListLoad()" in javascript
    assert "listReq=fetch(prsAlarmListUrl()" not in javascript
    ack = _between(javascript, "function prsAlarmAck", "function prsAlarmOpenList")
    assert 'body:JSON.stringify({id:String(id)})' in ack
    assert 'method:"PUT"' in ack
    assert "x:" not in ack
    assert '"x"' not in ack
    assert "Активна, не квитирована" in javascript
    assert "Активна, квитирована" in javascript
    assert "Пропала, не квитирована" in javascript
    assert "window.prsAlarmListOpen?3000:5000" in javascript
    assert "window.prsAlarmMonitorTimer=setInterval(function(){prsAlarmMonitorTick()},every)" in javascript
    assert "clearInterval(window.prsAlarmMonitorTimer)" in javascript
    assert "if(window.prsAlarmMonitorTimer&&window.prsAlarmMonitorEvery===every)return" in javascript
    assert MENU_LITERAL in javascript
    assert 'case"prsTag":a("tags"===n?["userFolders","tags"]:["__copy__","__active__","__delete__","alerts","methods"]);' in javascript
    assert 'case"prsAlert":a(["__copy__","methods","__active__","__delete__"]);' in javascript
    assert 'case"prsModelNode":a(["methodFolders","catalogMethods","methodDescription","__active__","__delete__"]);' in javascript
    assert "--prs-tree-rollup-strip-width:3.35rem" in css
    assert "function prsBindOwnMenu(box)" in javascript
    assert "function prsBindRollupMenu(strip)" in javascript
    assert "function prsTreeSetOwnMarks(item,marks)" in javascript
    assert "function prsMethodIdByParameter(item,byDn)" in javascript
    assert "prsAlarmCloseList();if(prsTreeRootIds.includes(n)||\"prsConnectorLinkedTag\"===r)prsFormDismiss();else fillForm(t)" in javascript
    assert 'row.closest&&row.closest("#services-tree")' in javascript
    assert 'querySelectorAll(\'#tree .list-group-item[role="treeitem"]\')' in javascript
    assert '#services-tree .list-group-item[role="treeitem"]' not in javascript
    assert 't.target.closest("input,button,.prs-node-actions")' in javascript
    assert 'e.target.closest("input,button,.prs-node-actions,.prs-problem-menu-btn,.prs-problem-menu-list")' in javascript
    assert "prsServicesForceAll" in javascript
    assert "prsServicesSelectAllOnLoad" not in javascript
    assert 'r.addEventListener("click",function(ev){ev.stopPropagation();var on=!!r.checked;prsServicesSetAllSelected(on);setTimeout(function(){r.checked=on,r.indeterminate=!1},0)},!0)' in javascript
    assert "ev.preventDefault(),ev.stopPropagation();prsServicesSetAllSelected" not in javascript
    assert "Object.keys(prsServicesSelected).forEach(function(k){prsServicesSelected[k]=!1})" in javascript
    assert 'class="item-icon fa-solid fa-server"' in javascript
    assert 'if(!t.querySelector("svg")){t.removeAttribute("data-prs-icon");t.classList.remove("fa-server");t.classList.add("fa-solid","fa-server")}' in javascript
    assert "prsServicesIconSvg" not in javascript
    assert "prs-services-root-icon" not in css
    assert '<rect x="2.35" y="3.2" width="11.3" height="9.6" rx="1.6"' in javascript
    assert "#tree .list-group-item[role=treeitem]>.item-icon.fa-solid{overflow:visible}" in css
    assert "#services-tree .list-group-item[role=treeitem]>.item-icon.fa-solid{overflow:visible;color:var(--prs-primary,#2c707f)!important}" in css
    assert "#tree .list-group-item[role=treeitem]>.item-icon.fa-solid,#services-tree" not in css
    assert ".fa-solid.fa-server{--prs-icon:url('data:image/svg+xml," in css
    assert "x%3D%222.35%22%20y%3D%223.2%22" in css
    assert "y%3D%221.55%22" not in css


def test_alarm_state_classification_and_dn_ancestors():
    _, javascript = _parts()
    script = (
        _between(javascript, "function prsAlarmEmpty", "function prsAlarmRememberDn")
        + _between(javascript, "function prsAlarmListField", "function prsAlarmOpenList")
        + r"""
function expect(actual, expected, label){
  if(actual!==expected) throw new Error(label+": "+JSON.stringify(actual));
}
expect(prsAlarmStateLabel({fired:1, finish:null, acked:null}), "Активна, не квитирована", "active nulls");
expect(prsAlarmStateLabel({fired:"2026-11-16T16:25:32", finish:"", acked:false}), "Активна, не квитирована", "active empties");
expect(prsAlarmStateLabel({fired:1, finish:0, acked:5}), "Активна, квитирована", "acked");
expect(prsAlarmStateLabel({fired:"t", finish:null, acked:"2026-11-16T16:26:00"}), "Активна, квитирована", "acked string");
expect(prsAlarmStateLabel({fired:100, finish:200, acked:null}), "Пропала, не квитирована", "gone keeps start");
expect(prsAlarmStateLabel({fired:false, finish:200, acked:""}), "Пропала, не квитирована", "gone empty fired");
expect(prsAlarmStateLabel({fired:1, finish:2, acked:3}), "", "gone acked is not drawn");
expect(prsAlarmStateLabel({fired:0, finish:null, acked:false}), "", "empty fired");
expect(prsAlarmMarkKind({fired:1, finish:null, acked:null}), "active", "active unacked is red");
expect(prsAlarmMarkKind({fired:1, finish:0, acked:5}), "active", "active acked is red");
expect(prsAlarmMarkKind({fired:100, finish:200, acked:null}), "gone", "gone unacked is yellow");
expect(prsAlarmMarkKind({fired:1, finish:2, acked:3}), "", "gone acked is not marked");
expect(prsAlarmMarkKind({fired:0, finish:null, acked:false}), "", "never fired is not marked");
expect(prsAlarmEmpty(null)&&prsAlarmEmpty("")&&prsAlarmEmpty(0)&&prsAlarmEmpty(false), true, "empties");
expect(prsAlarmEmpty("0"), false, "string zero is a stamp");
var root="cn=objects,cn=prs";
var alarm="cn=Высокий,cn=Уровень,cn=Насос,cn=objects,cn=prs";
expect(prsAlarmDnUnder(alarm, root), true, "collapsed objects root");
expect(prsAlarmDnUnder(alarm, "cn=Насос,cn=objects,cn=prs"), true, "object");
expect(prsAlarmDnUnder(alarm, alarm), true, "the alarm itself");
expect(prsAlarmDnUnder(alarm, "cn=tags,cn=prs"), false, "other root");
expect(prsAlarmDnUnder("cn=objectsX,cn=prs", root), false, "suffix boundary");
expect(prsAlarmRootDn("objects"), root, "root dn");
expect(prsAlarmRootDn("tags"), "cn=tags,cn=prs", "tags root");
expect(prsAlarmIsGuid("objects"), false, "root is not a guid");
expect(prsAlarmIsGuid("8732294c-7312-1041-8c21-0dcaaf570565"), true, "guid");
var fields={};
function prsAlarmListHost(){return {querySelector:function(sel){return fields[sel.slice(1)]||null}}}
function prsAlarmUrl(query){return "https://stand/v1/alarms/"+(query||"")}
function prsTagGetTimeQueryValue(value){var text=String(value||"").trim();return text||null}
fields={
  "prs-alarm-key-parent":{value:"8732294c-7312-1041-8c21-0dcaaf570565"},
  "prs-alarm-key-getChildren":{checked:false},
  "prs-alarm-key-format":{checked:false},
  "prs-alarm-key-fired":{checked:true},
  "prs-alarm-key-start":{value:""},
  "prs-alarm-key-finish":{value:""},
  "prs-alarm-key-count":{value:""}
};
expect(prsAlarmListUrl(), "https://stand/v1/alarms/?parentId=8732294c-7312-1041-8c21-0dcaaf570565", "default is parent only");
fields["prs-alarm-key-fired"].checked=false;
fields["prs-alarm-key-getChildren"].checked=true;
fields["prs-alarm-key-count"].value="2";
expect(prsAlarmListUrl(), "https://stand/v1/alarms/?parentId=8732294c-7312-1041-8c21-0dcaaf570565&getChildren=true&fired=false&count=2", "changed keys");
expect(prsAlarmPathLabel("cn=Высокий уровень,cn=Уровень,cn=Насос,cn=Цех,cn=objects,cn=prs"), "Цех→Насос→Уровень", "object to tag");
expect(prsAlarmPathLabel("cn=Порог,cn=Давление,cn=tags,cn=prs"), "Давление", "tag only");
expect(prsAlarmPathLabel(""), "", "no dn");
"""
    )
    node = shutil.which("node")
    assert node, "Node.js is required to check alarm state classification"
    completed = subprocess.run([node, "-e", script], check=False, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr or completed.stdout


def test_alarm_dots_keep_active_red_and_gone_orange_apart():
    _, javascript = _parts()
    script = (
        _between(javascript, "function prsAlarmPlaceDot", "function prsAlarmSyncNodeMenu")
        + r"""
function Element(className, attrs){
  this.className=className||"";
  this.attrs=attrs||{};
  this.children=[];
  this.parentNode=null;
}
Element.prototype.getAttribute=function(name){return Object.prototype.hasOwnProperty.call(this.attrs,name)?this.attrs[name]:null};
Element.prototype.setAttribute=function(name,value){this.attrs[name]=value};
Element.prototype.matchesChild=function(sel){
  var names=this.className.split(/\s+/);
  var has=function(name){return names.indexOf(name)>=0};
  if(sel===":scope > .prs-alarm-pulse") return has("prs-alarm-pulse");
  if(sel===":scope > .prs-alarm-pulse-gone") return has("prs-alarm-pulse-gone");
  if(sel===":scope > .prs-alarm-pulse:not(.prs-alarm-pulse-gone)") return has("prs-alarm-pulse")&&!has("prs-alarm-pulse-gone");
  if(sel===":scope > .prs-node-own-marks") return has("prs-node-own-marks");
  if(sel===":scope > .prs-tree-active-btn") return has("prs-tree-active-btn");
  if(sel===":scope > .item-icon") return has("item-icon");
  if(sel===":scope > .prs-tree-rollup-strip:not(.prs-tree-rollup-strip--spacer)") return has("prs-tree-rollup-strip")&&!has("prs-tree-rollup-strip--spacer");
  if(sel===":scope > .prs-node-actions") return has("prs-node-actions");
  throw new Error("unexpected selector "+sel);
};
Element.prototype.querySelector=function(sel){
  for(var i=0;i<this.children.length;i++) if(this.children[i].matchesChild(sel)) return this.children[i];
  return null;
};
Element.prototype.querySelectorAll=function(sel){
  var found=this.children.filter(function(child){return child.matchesChild(sel)});
  return {forEach:function(fn){found.forEach(fn)}};
};
Element.prototype.removeChild=function(node){
  var index=this.children.indexOf(node);
  if(index>=0) this.children.splice(index,1);
  node.parentNode=null;
};
Element.prototype.insertBefore=function(node,anchor){
  if(node.parentNode) node.parentNode.removeChild(node);
  node.parentNode=this;
  var index=this.children.indexOf(anchor);
  if(index<0) this.children.push(node); else this.children.splice(index,0,node);
  return node;
};
Element.prototype.appendChild=function(node){
  if(node.parentNode) node.parentNode.removeChild(node);
  node.parentNode=this;
  this.children.push(node);
  return node;
};
Element.prototype.insertAdjacentElement=function(where,node){
  if(where!=="afterend"||!this.parentNode) throw new Error("bad insert");
  var parent=this.parentNode, index=parent.children.indexOf(this);
  if(node.parentNode) node.parentNode.removeChild(node);
  node.parentNode=parent;
  parent.children.splice(index+1,0,node);
  return node;
};
Element.prototype.remove=function(){if(this.parentNode) this.parentNode.removeChild(this)};
var document={createElement:function(){return new Element()}};
function classes(row){return row.children.map(function(child){return child.className}).join("|")}
function expect(actual, expected, label){
  if(actual!==expected) throw new Error(label+": "+JSON.stringify(actual));
}
var alertRow=new Element("",{objectClass:"prsAlert"});
alertRow.appendChild(new Element("item-icon"));
alertRow.appendChild(new Element("prs-node-actions"));
prsAlarmPlaceDot(alertRow,"gone");
prsAlarmPlaceDot(alertRow,"active");
expect(classes(alertRow), "item-icon|prs-alarm-pulse|prs-alarm-pulse prs-alarm-pulse-gone|prs-node-actions", "alert keeps red before orange");
expect(alertRow.querySelector(":scope > .prs-alarm-pulse:not(.prs-alarm-pulse-gone)").title, "В ветке есть активная тревога", "red title");
expect(alertRow.querySelector(":scope > .prs-alarm-pulse-gone").title, "В ветке есть пропавшая неквитированная тревога", "orange title");
prsAlarmClearDot(alertRow,"active");
expect(classes(alertRow), "item-icon|prs-alarm-pulse prs-alarm-pulse-gone|prs-node-actions", "clearing active leaves orange");
prsAlarmClearDot(alertRow,"gone");
expect(classes(alertRow), "item-icon|prs-node-actions", "clearing gone removes orange");
var parentRow=new Element("",{objectClass:"prsTag"});
parentRow.appendChild(new Element("item-icon"));
parentRow.appendChild(new Element("prs-tree-rollup-strip"));
parentRow.appendChild(new Element("prs-node-actions"));
prsAlarmPlaceDot(parentRow,"active");
prsAlarmPlaceDot(parentRow,"gone");
expect(classes(parentRow), "item-icon|prs-alarm-pulse|prs-alarm-pulse prs-alarm-pulse-gone|prs-tree-rollup-strip|prs-node-actions", "parent dots sit before the rollup");
prsAlarmPlaceDot(parentRow,"gone");
prsAlarmPlaceDot(parentRow,"active");
expect(classes(parentRow), "item-icon|prs-alarm-pulse|prs-alarm-pulse prs-alarm-pulse-gone|prs-tree-rollup-strip|prs-node-actions", "placing again keeps the order");
"""
    )
    node = shutil.which("node")
    assert node, "Node.js is required to check alarm dots"
    completed = subprocess.run([node, "-e", script], check=False, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr or completed.stdout


def test_alarm_menu_is_hidden_outside_object_and_tag_trees():
    _, javascript = _parts()
    script = (
        _between(javascript, "function prsAlarmSyncNodeMenu", "function prsAlarmRowHit")
        + _between(javascript, "function prsUserFolderRootId", "function prsUserFolderMenuItems")
        + r"""
function Element(className, attrs){
  this.className=className||"";
  this.attrs=attrs||{};
  this.id=this.attrs.id||"";
  this.children=[];
  this.parentElement=null;
  this.previousElementSibling=null;
  this.classList={remove:function(){}};
}
Element.prototype.getAttribute=function(name){return Object.prototype.hasOwnProperty.call(this.attrs,name)?this.attrs[name]:null};
Element.prototype.setAttribute=function(name,value){this.attrs[name]=value};
Element.prototype.closest=function(){return null};
Element.prototype.matchesChild=function(sel){
  if(sel===":scope > .prs-node-actions") return this.className==="prs-node-actions";
  if(sel===":scope > .prs-node-menu") return this.className==="prs-node-menu";
  if(sel==='[data-tb="__alarms__"]') return this.attrs["data-tb"]==="__alarms__";
  if(sel==='[data-tb="__copy__"]') return this.attrs["data-tb"]==="__copy__";
  throw new Error("unexpected selector "+sel);
};
Element.prototype.querySelector=function(sel){
  for(var i=0;i<this.children.length;i++) if(this.children[i].matchesChild(sel)) return this.children[i];
  return null;
};
Element.prototype.removeChild=function(node){
  var index=this.children.indexOf(node);
  if(index>=0) this.children.splice(index,1);
  node.parentElement=null;
};
Element.prototype.appendChild=function(node){
  if(node.parentElement) node.parentElement.removeChild(node);
  node.parentElement=this;
  this.children.push(node);
  return node;
};
Element.prototype.insertBefore=function(node,anchor){
  if(node.parentElement) node.parentElement.removeChild(node);
  node.parentElement=this;
  var index=this.children.indexOf(anchor);
  if(index<0) this.children.push(node); else this.children.splice(index,0,node);
  return node;
};
Element.prototype.remove=function(){if(this.parentElement) this.parentElement.removeChild(this)};
Element.prototype.addEventListener=function(){};
var document={createElement:function(){return new Element()}};
function prsCloseTreeActionMenus(){}
function prsToolbarClick(){}
function expect(cond, label){if(!cond) throw new Error(label)}
function menuOf(row){
  var actions=new Element("prs-node-actions");
  var menu=new Element("prs-node-menu");
  menu.appendChild(new Element("",{"data-tb":"__copy__"}));
  actions.appendChild(menu);
  row.appendChild(actions);
  return menu;
}
function alarms(row){
  return row.querySelector(":scope > .prs-node-actions").querySelector(":scope > .prs-node-menu").querySelector('[data-tb="__alarms__"]');
}
function root(id){
  var row=new Element("",{id:id, role:"treeitem"});
  menuOf(row);
  return row;
}
function childOf(parent){
  var group=new Element("",{role:"group"});
  group.previousElementSibling=parent;
  var row=new Element("",{role:"treeitem"});
  row.parentElement=group;
  menuOf(row);
  return row;
}
["connectors","methods","schedules","dataStorages"].forEach(function(id){
  var row=root(id);
  var menu=row.querySelector(":scope > .prs-node-actions").querySelector(":scope > .prs-node-menu");
  menu.appendChild(new Element("",{"data-tb":"__alarms__"}));
  prsAlarmSyncNodeMenu(row);
  expect(!alarms(row), id+" root drops the alarms item");
});
var connectors=root("connectors");
var folder=childOf(connectors);
prsAlarmSyncNodeMenu(folder);
expect(!alarms(folder), "folder under connectors");
var connector=childOf(folder);
prsAlarmSyncNodeMenu(connector);
expect(!alarms(connector), "connector under its folder");
["objects","tags"].forEach(function(id){
  var row=root(id);
  prsAlarmSyncNodeMenu(row);
  var btn=alarms(row);
  var menu=row.querySelector(":scope > .prs-node-actions").querySelector(":scope > .prs-node-menu");
  expect(!!btn && btn.title==="Тревоги", id+" root keeps alarms");
  expect(menu.children[0]===btn, id+" inserts alarms before copy");
});
var objects=root("objects");
var objectFolder=childOf(objects);
prsAlarmSyncNodeMenu(objectFolder);
expect(!!alarms(objectFolder), "folder under objects");
var tag=childOf(objectFolder);
prsAlarmSyncNodeMenu(tag);
expect(!!alarms(tag), "tag under objects");
var tags=root("tags");
var tagUnderTags=childOf(tags);
tagUnderTags.attrs.objectClass="prsTag";
prsAlarmSyncNodeMenu(tagUnderTags);
expect(!!alarms(tagUnderTags), "tag under tags");
var method=childOf(tag);
method.attrs.objectClass="prsMethod";
var methodMenu=method.querySelector(":scope > .prs-node-actions").querySelector(":scope > .prs-node-menu");
methodMenu.appendChild(new Element("",{"data-tb":"__alarms__"}));
prsAlarmSyncNodeMenu(method);
expect(!alarms(method), "method under a tag drops alarms");
var methodUnderTags=childOf(tagUnderTags);
methodUnderTags.attrs.objectClass="prsMethod";
prsAlarmSyncNodeMenu(methodUnderTags);
expect(!alarms(methodUnderTags), "method under tags has no alarms item");
var alertRow=childOf(tag);
alertRow.attrs.objectClass="prsAlert";
prsAlarmSyncNodeMenu(alertRow);
expect(!!alarms(alertRow), "alert under a tag keeps alarms");
"""
    )
    node = shutil.which("node")
    assert node, "Node.js is required to check the alarm menu"
    completed = subprocess.run([node, "-e", script], check=False, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr or completed.stdout
