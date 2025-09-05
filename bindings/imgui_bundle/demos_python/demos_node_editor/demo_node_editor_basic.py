# Adapted from
# https://github.com/thedmd/imgui-node-editor/blob/master/examples/basic-interaction-example/basic-interaction-example.cpp
from __future__ import annotations

import copy
import threading
from enum import Enum
from operator import truediv
from typing import List
from dataclasses import dataclass
from imgui_bundle import (
    imgui,
    imgui_node_editor as ed, ImVec2Like, ImColor,
)
from imgui_bundle.immapp import static, run_anon_block
from imgui_bundle import imgui_color_text_edit, imgui_md
from typing_extensions import Any

TextEditor = imgui_color_text_edit.TextEditor

ImU32 = int

import os

# Fallback for __file__ in Pyodide
if '__file__' not in globals():
    __file__ = os.getcwd() + '/script.py'

import io
import sys
import threading
from contextlib import contextmanager

# -------------------------------------------------
# 线程本地存储：每个线程有自己的 StringIO 实例
# -------------------------------------------------
_tls = threading.local()


def _get_io():
    """获取当前线程私有的 StringIO（惰性创建）"""
    if not hasattr(_tls, 'buf'):
        _tls.buf = io.StringIO()
    return _tls.buf


# -------------------------------------------------
# 全局可重入锁，保证 sys.stdout 替换不会并发冲突
# -------------------------------------------------
_redirect_lock = threading.RLock()


@contextmanager
def _capture_stdout_stderr():
    """
    把当前线程的 sys.stdout / sys.stderr 重定向到 _tls.buf。
    退出时自动还原。
    """
    buf = _get_io()
    buf.seek(0)
    buf.truncate(0)

    # 保存原始流
    orig_stdout, orig_stderr = sys.stdout, sys.stderr

    # 把当前线程的私有 StringIO 设为“全局”流
    sys.stdout = buf
    sys.stderr = buf
    try:
        yield buf
    finally:
        # 还原
        sys.stdout = orig_stdout
        sys.stderr = orig_stderr


# -------------------------------------------------
# 线程安全的 exec 封装
# -------------------------------------------------
def exec_capture(source: str, global_dict=None, local_dict=None):
    """
    线程安全地执行一段 Python 源码，并捕获其 stdout/stderr。
    返回 (exec 返回值, 捕获到的字符串)
    """
    if global_dict is None:
        global_dict = {}
    if local_dict is None:
        local_dict = global_dict

    # 用锁保证“替换/还原”期间不会被别的线程插一脚
    with _redirect_lock:
        with _capture_stdout_stderr() as buf:
            exec(source, global_dict, local_dict)
            captured = buf.getvalue()
    return None, captured


class IdProvider:
    """A simple utility to obtain unique ids, and to be able to restore them at each frame"""

    _next_id: int = 1

    def next_id(self):
        """Gets a new unique id"""
        r = self._next_id
        self._next_id += 1
        return r

    def reset(self):
        """Resets the counter (called at each frame)"""
        self._next_id = 1


ID = IdProvider()


class ImGuiEx:
    """Some additional tools for ImGui. Provide columns via begin/end_group"""

    @staticmethod
    def begin_column():
        imgui.begin_group()

    @staticmethod
    def next_column():
        imgui.end_group()
        imgui.same_line()
        imgui.begin_group()

    @staticmethod
    def end_column():
        imgui.end_group()


@dataclass
class Position:
    x: float
    y: float


@dataclass
class NodeDataInfo:
    id: int
    inputs: List[int]
    outputs: List[int]
    code: str
    position: Position


@dataclass
class NodeEditInfo:
    id: ed.NodeId
    inputs: List[ed.PinId]
    outputs: List[ed.PinId]
    code: str
    position: imgui.ImVec2

    def __init__(
            self,
            id: ed.NodeId,
            inputs: List[ed.PinId],
            outputs: List[ed.PinId],
            code: str,
            position: imgui.ImVec2 = None
    ):
        self.id = id
        self.inputs = inputs
        self.outputs = outputs
        self.code = code
        if position is None:
            position = imgui.ImVec2(50 * id.id(), 50 * id.id())
        self.position = position

    def to_node_data_info(self):
        return NodeDataInfo(
            self.id.id(),
            [input.id() for input in self.inputs],
            [output.id() for output in self.outputs],
            self.code,
            Position(self.position.x, self.position.y)
        )


@dataclass
class LinkDataInfo:
    id: int
    input: int
    output: int


@dataclass
class LinkEditInfo:
    id: ed.LinkId
    input_id: ed.PinId
    output_id: ed.PinId

    def to_link_data_info(self):
        return LinkDataInfo(
            self.id.id(),
            self.input_id.id(),
            self.output_id.id()
        )


def _prepare_text_editor():
    with open(__file__, encoding="utf8") as f:
        this_file_code = f.read()
    editor = TextEditor()
    editor.set_text(this_file_code)
    editor.set_language_definition(TextEditor.LanguageDefinitionId.python)
    return editor


def show_label(label: str, color: ImU32):
    """
    auto showLabel = [](const char* label, ImColor color)
    {
        ImGui::SetCursorPosY(ImGui::GetCursorPosY() - ImGui::GetTextLineHeight());
        auto size = ImGui::CalcTextSize(label);

        auto padding = ImGui::GetStyle().FramePadding;
        auto spacing = ImGui::GetStyle().ItemSpacing;

        ImGui::SetCursorPos(ImGui::GetCursorPos() + ImVec2(spacing.x, -spacing.y));

        auto rectMin = ImGui::GetCursorScreenPos() - padding;
        auto rectMax = ImGui::GetCursorScreenPos() + size + padding;

        auto drawList = ImGui::GetWindowDrawList();
        drawList->AddRectFilled(rectMin, rectMax, color, size.y * 0.15f);
        ImGui::TextUnformatted(label);
    };
    """
    imgui.set_cursor_pos_y(imgui.get_cursor_pos_y() - imgui.get_text_line_height())
    size = imgui.calc_text_size(label)
    padding = imgui.get_style().frame_padding
    spacing = imgui.get_style().item_spacing
    imgui.set_cursor_pos(imgui.get_cursor_pos() + imgui.ImVec2(spacing.x, -spacing.y))
    rect_min = imgui.get_cursor_screen_pos() - padding
    rect_max = imgui.get_cursor_screen_pos() + size + padding
    draw_list = imgui.get_window_draw_list()
    draw_list.add_rect_filled(rect_min, rect_max, color, size.y * 0.15)
    imgui.text_unformatted(label)
    return


class NodeEditContext:
    node_id: ed.NodeId


@dataclass
class ExecuteGraph:
    links: List[LinkDataInfo]
    nodes: List[NodeDataInfo]


class ExecuteContext:
    execute_graph: ExecuteGraph
    pin_to_value: dict[int, Any]
    current_output: str

    def __init__(
            self,
            execute_graph: ExecuteGraph
    ):
        self.execute_graph = copy.deepcopy(execute_graph)
        self.pin_to_value = dict()
        self.current_output = ""

    def run(self):
        loop_index = 0
        while True:
            no_node_handled_in_this_loop = True
            self.current_output += f'Loop {loop_index} begin\n'
            for node in self.execute_graph.nodes:
                if hasattr(node, "finished"):
                    continue
                self.current_output += f'  Node {node.id} begin\n'
                local_vars = dict()
                node_waiting = False
                for input_index, input_pin in enumerate(node.inputs):
                    if input_pin in self.pin_to_value:
                        local_vars[f'_in{input_index}'] = self.pin_to_value[input_pin]
                    else:
                        self.current_output += f'  Node {node.id} waiting for _in{input_index}\n'
                        node_waiting = True
                        continue
                if node_waiting:
                    self.current_output += f'  Node {node.id} end\n'
                    continue
                try:
                    self.current_output += f'  Node {node.id} before execute \n'
                    _, output = exec_capture(node.code, {}, local_vars)
                    self.current_output += f'  Node {node.id} after execute, output: {output}\n'
                except Exception as e:
                    self.current_output += f'  Node {node.id} execute error: {e}\n'
                for output_index, output_pin in enumerate(node.outputs):
                    if f'_out{output_index}' in local_vars:
                        self.pin_to_value[output_pin] = local_vars[f'_out{output_index}']
                        self.current_output += f'    Output pin {output_pin} = {local_vars[f"_out{output_index}"]}\n'
                    else:
                        self.pin_to_value[output_pin] = None
                        self.current_output += f'    Output pin {output_pin} = None\n'
                    for link in self.execute_graph.links:
                        if link.input == output_pin:
                            self.pin_to_value[link.output] = self.pin_to_value[output_pin]
                            self.current_output += f'    Pin {link.input} transfer to pin {link.output}\n'
                self.current_output += f'  Node {node.id} end\n'
                node.finished = True
                no_node_handled_in_this_loop = False
            self.current_output += f'Loop {loop_index} end\n'
            if no_node_handled_in_this_loop:
                self.current_output += f'Loop {loop_index} end and no nodes get handled. Loop break.\n'
                break


class DemoNodeEditorPanel(Enum):
    NODE_EDIT = 1
    EXECUTE = 2


class ExecutePanel:
    execute_graph: ExecuteGraph = None
    current_execute_context: ExecuteContext = None
    log_editor: TextEditor = None

    @staticmethod
    def _prepare_log_editor():
        editor = TextEditor()
        editor.set_read_only_enabled(True)
        editor.set_text("")
        editor.set_language_definition(TextEditor.LanguageDefinitionId.none)
        return editor

    def on_execute(self):
        imgui.separator()
        if imgui.button("run"):
            self.current_execute_context = ExecuteContext(
                self.execute_graph
            )
            t1 = threading.Thread(target=self.current_execute_context.run, args=())
            t1.start()
            pass
        imgui.same_line()
        if imgui.button("slow run"):
            pass
        imgui.same_line()
        if imgui.button("stop"):
            pass
        imgui.same_line()
        if imgui.button("clear"):
            self.current_execute_context = ExecuteContext(
                self.execute_graph
            )
            pass
        imgui.separator()
        if self.current_execute_context is not None:
            log_text = self.current_execute_context.current_output
        else:
            log_text = ""
        if self.log_editor is None:
            self.log_editor = self._prepare_log_editor()
        if self.log_editor.get_text() != log_text:
            self.log_editor.set_text(log_text)
        self.log_editor.render("Code")
        # imgui.text(log_text)


class DemoNodeEditor:
    current_panel: DemoNodeEditorPanel = DemoNodeEditorPanel.NODE_EDIT
    execute_panel = ExecutePanel()
    # Struct to hold basic information about connection between
    # pins. Note that connection (aka. link) has its own ID.
    # This is useful later with dealing with selections, deletion
    # or other operations.

    # Flag set for first frame only, some action need to be executed once.
    is_first_frame: bool = True
    # List of live links. It is dynamic unless you want to create read-only view over nodes.
    links: List[LinkEditInfo]
    # Counter to help generate link ids. In real application this will probably
    # be based on pointers to user data structure.
    next_link_id: int = 1000

    # List of live links. It is dynamic unless you want to create read-only view over nodes.
    nodes: List[NodeEditInfo]
    # Counter to help generate link ids. In real application this will probably
    # be based on pointers to user data structure.
    next_node_id: int = 2000

    node_edit_context = NodeEditContext()

    def __init__(self):
        self.links = []
        self.nodes = []
        self.nodes.append(
            NodeEditInfo(
                ed.NodeId(ID.next_id()),
                [ed.PinId(ID.next_id())],
                [ed.PinId(ID.next_id())],
                ""
            )
        )
        self.nodes.append(
            NodeEditInfo(
                ed.NodeId(ID.next_id()),
                [
                    ed.PinId(ID.next_id()),
                    ed.PinId(ID.next_id()),
                ],
                [ed.PinId(ID.next_id())],
                ""
            )
        )
        self.nodes.append(
            NodeEditInfo(
                ed.NodeId(ID.next_id()),
                [],
                [ed.PinId(ID.next_id())],
                ""
            )
        )
        self.nodes.append(
            NodeEditInfo(
                ed.NodeId(ID.next_id()),
                [ed.PinId(ID.next_id())],
                [],
                ""
            )
        )

    def build_execute_graph(self):
        return ExecuteGraph(
            [link.to_link_data_info() for link in self.links],
            [node.to_node_data_info() for node in self.nodes]
        )

    def find_pin(self, id: ed.PinId):
        """
            Pin* FindPin(ed::PinId id)
            {
                if (!id)
                    return nullptr;

                for (auto& node : m_Nodes)
                {
                    for (auto& pin : node.Inputs)
                        if (pin.ID == id)
                            return &pin;

                    for (auto& pin : node.Outputs)
                        if (pin.ID == id)
                            return &pin;
                }

                return nullptr;
            }
        """
        if not id:
            return None
        for (node) in self.nodes:
            for pin in node.inputs:
                if pin == id:
                    return pin
            for pin in node.outputs:
                if pin == id:
                    return pin
        return None

    def on_frame(self):
        if imgui.begin_tab_bar("MyTabBar", 0):
            if imgui.begin_tab_item("Node Edit")[0]:
                self.current_panel = DemoNodeEditorPanel.NODE_EDIT
                imgui.end_tab_item()
            if imgui.begin_tab_item("Execute")[0]:
                self.execute_panel.execute_graph = self.build_execute_graph()
                self.current_panel = DemoNodeEditorPanel.EXECUTE
                imgui.end_tab_item()
            imgui.end_tab_bar()

        # imgui.same_line()
        #
        # if (imgui.button("TODO: Show Text Editor")):
        #     print("fuck you")
        #
        #     if not hasattr(self, "editor"):
        #         self.editor = _prepare_text_editor()
        #     editor = self.editor
        #
        #     imgui_md.render(
        #         """
        # # ImGuiColorTextEdit
        # [ImGuiColorTextEdit](https://github.com/BalazsJako/ImGuiColorTextEdit)  is a colorizing text editor for ImGui, able to colorize C, C++, hlsl, Sql, angel_script and lua code
        #     """
        #     )
        #
        #     def show_palette_buttons():
        #         if imgui.small_button("Dark palette"):
        #             editor.set_palette(TextEditor.PaletteId.dark)
        #         imgui.same_line()
        #         if imgui.small_button("Light palette"):
        #             editor.set_palette(TextEditor.PaletteId.light)
        #         imgui.same_line()
        #         if imgui.small_button("Retro blue palette"):
        #             editor.set_palette(TextEditor.PaletteId.retro_blue)
        #         imgui.same_line()
        #         if imgui.small_button("Mariana palette"):
        #             editor.set_palette(TextEditor.PaletteId.mariana)
        #
        #     show_palette_buttons()
        #     code_font = imgui_md.get_code_font()
        #     imgui.push_font(code_font.font, code_font.size)
        #     editor.render("Code")
        #     imgui.pop_font()
        #
        # imgui.same_line()
        #
        # if (imgui.button("TODO: Add Node")):
        #     print("fuck you")

        imgui.same_line()
        io = imgui.get_io()
        fps_text = f"FPS: {io.framerate:.2f}FPS"
        imgui.set_cursor_pos_x(imgui.get_window_width() - imgui.calc_text_size(fps_text).x)
        imgui.text(fps_text)

        if self.current_panel == DemoNodeEditorPanel.NODE_EDIT:
            self.on_node_graph()
        elif self.current_panel == DemoNodeEditorPanel.EXECUTE:
            self.on_execute()

    def on_execute(self):
        self.execute_panel.on_execute()
        return

    def on_node_graph(self):

        # Start interaction with editor.
        ed.begin("My Editor", imgui.ImVec2(0.0, 0.0))

        #######################################################################
        # 1) Commit known data to editor
        #######################################################################

        for node in self.nodes:
            # Submit Node
            ed.begin_node(node.id)  # This function emulates an anonymous block and
            imgui.text("Node " + str(node.id.id()))  # will be evaluated right after its definition

            if node.inputs is not None and len(node.inputs):
                imgui.begin_group()
                for index, pin in enumerate(node.inputs):
                    ed.begin_pin(pin, ed.PinKind.input)
                    imgui.text("->In" + str(index))
                    ed.end_pin()
                imgui.end_group()
                imgui.same_line()

            imgui.begin_group()
            if self.is_first_frame:
                if node.position is not None:
                    ed.set_node_position(node.id, node.position)
            else:
                node.position = ed.get_node_position(node.id)

            calc_code_size = imgui.calc_text_size(node.code)
            code_x = calc_code_size.x + 64
            if code_x > 512:
                code_x = 512
            # if code_x < 128:
            #     code_x = 128
            code_y = calc_code_size.y + 64
            if code_y > 512:
                code_y = 512
            # if code_y < 128:
            #     code_y = 128
            _, node.code = imgui.input_text_multiline(
                label="##Node " + str(node.id.id()) + " Code",
                str=node.code,
                size=(code_x, code_y)
            )

            imgui.end_group()

            if node.outputs is not None and len(node.outputs):
                imgui.same_line()
                imgui.begin_group()
                for index, pin in enumerate(node.outputs):
                    ed.begin_pin(pin, ed.PinKind.output)
                    imgui.text("Out" + str(index) + "->")
                    ed.end_pin()
                imgui.end_group()

            ed.end_node()

        # Submit Links
        for linkInfo in self.links:
            ed.link(linkInfo.id, linkInfo.input_id, linkInfo.output_id)

        #######################################################################
        # 2) Handle interactions
        #######################################################################
        # Handle creation action, returns true if editor want to create new object (node or link)
        if ed.begin_create():

            line_pin_id_1 = ed.PinId()
            line_pin_id_2 = ed.PinId()

            if ed.query_new_link(line_pin_id_1, line_pin_id_2):
                self.create_link_if_legal(line_pin_id_1, line_pin_id_2)

            '''
            ed::PinId pinId = 0;
            if (ed::QueryNewNode(&pinId))
            {
                newLinkPin = FindPin(pinId);
                if (newLinkPin)
                    showLabel("+ Create Node", ImColor(32, 45, 32, 180));

                if (ed::AcceptNewItem())
                {
                    createNewNode  = true;
                    newNodeLinkPin = FindPin(pinId);
                    newLinkPin = nullptr;
                    ed::Suspend();
                    ImGui::OpenPopup("Create New Node");
                    ed::Resume();
                }
            }
            '''

            pin_id = ed.PinId()
            if ed.query_new_node(pin_id):
                new_link_pin = self.find_pin(pin_id)
                if new_link_pin:
                    show_label("+ Create Node", ImU32(((32 * 256 + 45) * 256 + 32) * 256 + 180))
                if ed.accept_new_item():
                    create_new_node = True
                    new_node_link_pin = self.find_pin(pin_id)
                    new_link_pin = None
                    ed.suspend()
                    imgui.open_popup("Create New Node")
                    ed.resume()

            ed.end_create()  # Wraps up object creation action handling.

        # Handle deletion action
        if ed.begin_delete():

            # There may be many links marked for deletion, let's loop over them.
            deleted_link_id = ed.LinkId()
            while ed.query_deleted_link(deleted_link_id):
                # If you agree that link can be deleted, accept deletion.
                if ed.accept_deleted_item():
                    # Then remove link from your data.
                    for link in self.links:
                        if link.id == deleted_link_id:
                            self.links.remove(link)
                            break
                # You may reject link deletion by calling:
                # ed.reject_deleted_item()

            ed.end_delete()  # Wrap up deletion action

        '''
        auto openPopupPosition = ImGui::GetMousePos();
        ed::Suspend();
        if (ed::ShowNodeContextMenu(&contextNodeId))
            ImGui::OpenPopup("Node Context Menu");
        else if (ed::ShowPinContextMenu(&contextPinId))
            ImGui::OpenPopup("Pin Context Menu");
        else if (ed::ShowLinkContextMenu(&contextLinkId))
            ImGui::OpenPopup("Link Context Menu");
        else if (ed::ShowBackgroundContextMenu())
        {
            ImGui::OpenPopup("Create New Node");
            newNodeLinkPin = nullptr;
        }
        ed::Resume();
        '''

        open_popup_position = imgui.get_mouse_pos()
        ed.suspend()
        context_node_id = ed.NodeId()
        if ed.show_node_context_menu(context_node_id):
            self.node_edit_context.node_id = context_node_id
            imgui.open_popup("Node Context Menu")
        else:
            context_pin_id = ed.PinId()
            if ed.show_pin_context_menu(context_pin_id):
                imgui.open_popup("Pin Context Menu")
            else:
                context_link_id = ed.LinkId()
                if ed.show_link_context_menu(context_link_id):
                    imgui.open_popup("Link Context Menu")
                else:
                    if ed.show_background_context_menu():
                        imgui.open_popup("Create New Node")
                        new_node_link_pin = None
        ed.resume()

        '''
        ed::Suspend();
        ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(8, 8));
        if (ImGui::BeginPopup("Node Context Menu"))
        {
            auto node = FindNode(contextNodeId);

            ImGui::TextUnformatted("Node Context Menu");
            ImGui::Separator();
            if (node)
            {
                ImGui::Text("ID: %p", node->ID.AsPointer());
                ImGui::Text("Type: %s", node->Type == NodeType::Blueprint ? "Blueprint" : (node->Type == NodeType::Tree ? "Tree" : "Comment"));
                ImGui::Text("Inputs: %d", (int)node->Inputs.size());
                ImGui::Text("Outputs: %d", (int)node->Outputs.size());
            }
            else
                ImGui::Text("Unknown node: %p", contextNodeId.AsPointer());
            ImGui::Separator();
            if (ImGui::MenuItem("Delete"))
                ed::DeleteNode(contextNodeId);
            ImGui::EndPopup();
        }

        if (ImGui::BeginPopup("Pin Context Menu"))
        {
            auto pin = FindPin(contextPinId);

            ImGui::TextUnformatted("Pin Context Menu");
            ImGui::Separator();
            if (pin)
            {
                ImGui::Text("ID: %p", pin->ID.AsPointer());
                if (pin->Node)
                    ImGui::Text("Node: %p", pin->Node->ID.AsPointer());
                else
                    ImGui::Text("Node: %s", "<none>");
            }
            else
                ImGui::Text("Unknown pin: %p", contextPinId.AsPointer());

            ImGui::EndPopup();
        }

        if (ImGui::BeginPopup("Link Context Menu"))
        {
            auto link = FindLink(contextLinkId);

            ImGui::TextUnformatted("Link Context Menu");
            ImGui::Separator();
            if (link)
            {
                ImGui::Text("ID: %p", link->ID.AsPointer());
                ImGui::Text("From: %p", link->StartPinID.AsPointer());
                ImGui::Text("To: %p", link->EndPinID.AsPointer());
            }
            else
                ImGui::Text("Unknown link: %p", contextLinkId.AsPointer());
            ImGui::Separator();
            if (ImGui::MenuItem("Delete"))
                ed::DeleteLink(contextLinkId);
            ImGui::EndPopup();
        }

        if (ImGui::BeginPopup("Create New Node"))
        {
            auto newNodePostion = openPopupPosition;
            //ImGui::SetCursorScreenPos(ImGui::GetMousePosOnOpeningCurrentPopup());

            //auto drawList = ImGui::GetWindowDrawList();
            //drawList->AddCircleFilled(ImGui::GetMousePosOnOpeningCurrentPopup(), 10.0f, 0xFFFF00FF);

            Node* node = nullptr;
            if (ImGui::MenuItem("Input Action"))
                node = SpawnInputActionNode();
            if (ImGui::MenuItem("Output Action"))
                node = SpawnOutputActionNode();
            if (ImGui::MenuItem("Branch"))
                node = SpawnBranchNode();
            if (ImGui::MenuItem("Do N"))
                node = SpawnDoNNode();
            if (ImGui::MenuItem("Set Timer"))
                node = SpawnSetTimerNode();
            if (ImGui::MenuItem("Less"))
                node = SpawnLessNode();
            if (ImGui::MenuItem("Weird"))
                node = SpawnWeirdNode();
            if (ImGui::MenuItem("Trace by Channel"))
                node = SpawnTraceByChannelNode();
            if (ImGui::MenuItem("Print String"))
                node = SpawnPrintStringNode();
            ImGui::Separator();
            if (ImGui::MenuItem("Comment"))
                node = SpawnComment();
            ImGui::Separator();
            if (ImGui::MenuItem("Sequence"))
                node = SpawnTreeSequenceNode();
            if (ImGui::MenuItem("Move To"))
                node = SpawnTreeTaskNode();
            if (ImGui::MenuItem("Random Wait"))
                node = SpawnTreeTask2Node();
            ImGui::Separator();
            if (ImGui::MenuItem("Message"))
                node = SpawnMessageNode();
            ImGui::Separator();
            if (ImGui::MenuItem("Transform"))
                node = SpawnHoudiniTransformNode();
            if (ImGui::MenuItem("Group"))
                node = SpawnHoudiniGroupNode();

            if (node)
            {
                BuildNodes();

                createNewNode = false;

                ed::SetNodePosition(node->ID, newNodePostion);

                if (auto startPin = newNodeLinkPin)
                {
                    auto& pins = startPin->Kind == PinKind::Input ? node->Outputs : node->Inputs;

                    for (auto& pin : pins)
                    {
                        if (CanCreateLink(startPin, &pin))
                        {
                            auto endPin = &pin;
                            if (startPin->Kind == PinKind::Input)
                                std::swap(startPin, endPin);

                            m_Links.emplace_back(Link(GetNextId(), startPin->ID, endPin->ID));
                            m_Links.back().Color = GetIconColor(startPin->Type);

                            break;
                        }
                    }
                }
            }

            ImGui::EndPopup();
        }
        else
            createNewNode = false;
        ImGui::PopStyleVar();
        ed::Resume();
        '''
        ed.suspend()
        imgui.push_style_var(imgui.StyleVar_.window_padding.value, imgui.ImVec2(8, 8))
        if imgui.begin_popup("Node Context Menu"):
            node = None
            for n in self.nodes:
                if n.id == self.node_edit_context.node_id:
                    node = n
                    break
            imgui.text_unformatted("Node Context Menu")
            imgui.separator()
            if node:
                imgui.text(f"ID: {node.id}")
                imgui.text(f"Inputs: {len(node.inputs)}")
                imgui.text(f"Outputs: {len(node.outputs)}")
            else:
                imgui.text(f"Unknown node: {self.node_edit_context.node_id}")
            imgui.separator()
            if imgui.menu_item("Delete", "", False)[0]:
                ed.delete_node(self.node_edit_context.node_id)
            imgui.end_popup()

        if imgui.begin_popup("Pin Context Menu"):
            pin = self.find_pin(context_pin_id)
            imgui.text_unformatted("Pin Context Menu")
            imgui.separator()
            if pin:
                imgui.text(f"ID: {pin}")
            else:
                imgui.text(f"Unknown pin: {context_pin_id}")
            imgui.end_popup()

        if imgui.begin_popup("Link Context Menu"):
            link = None
            for l in self.links:
                if l.id == context_link_id:
                    link = l
                    break
            imgui.text_unformatted("Link Context Menu")
            imgui.separator()
            if link:
                imgui.text(f"ID: {link.id}")
                imgui.text(f"From: {link.output_id}")
                imgui.text(f"To: {link.input_id}")
            else:
                imgui.text(f"Unknown link: {context_link_id}")
            imgui.separator()
            if imgui.menu_item("Delete", "", False)[0]:
                ed.delete_link(context_link_id)
            imgui.end_popup()

        if imgui.begin_popup("Create New Node"):
            new_node_position = open_popup_position
            node = None
            if imgui.menu_item("Input Action", "", False)[0]:
                pass
            if imgui.menu_item("Output Action", "", False)[0]:
                pass
            if imgui.menu_item("Branch", "", False)[0]:
                pass
            if imgui.menu_item("Do N", "", False)[0]:
                pass
            if imgui.menu_item("Set Timer", "", False)[0]:
                pass
            if imgui.menu_item("Less", "", False)[0]:
                pass
            if imgui.menu_item("Weird", "", False)[0]:
                pass
            if imgui.menu_item("Trace by Channel", "", False)[0]:
                pass
            if imgui.menu_item("Print String", "", False)[0]:
                pass
            imgui.separator()
            if imgui.menu_item("Comment", "", False)[0]:
                pass
            imgui.separator()
            if imgui.menu_item("Sequence", "", False)[0]:
                pass
            if imgui.menu_item("Move To", "", False)[0]:
                pass
            if imgui.menu_item("Random Wait", "", False)[0]:
                pass
            imgui.separator()
            if imgui.menu_item("Message", "", False)[0]:
                pass
            imgui.separator()
            if imgui.menu_item("Transform", "", False)[0]:
                pass
            if imgui.menu_item("Group", "", False)[0]:
                pass

            if node:
                # BuildNodes()

                create_new_node = False

                ed.set_node_position(node.id, new_node_position)

                if 'new_node_link_pin' in locals():
                    start_pin = new_node_link_pin
                    pins = node.outputs if start_pin.kind == ed.PinKind.input else node.inputs

                    for pin in pins:
                        if True:  # CanCreateLink(startPin, &pin)
                            end_pin = pin
                            if start_pin.kind == ed.PinKind.input:
                                start_pin, end_pin = end_pin, start_pin

                            self.links.append(
                                LinkEditInfo(
                                    ed.LinkId(ID.next_id()),
                                    start_pin,
                                    end_pin
                                )
                            )
                            # m_Links.back().Color = GetIconColor(startPin->Type);

                            break

            imgui.end_popup()
        else:
            create_new_node = False
        imgui.pop_style_var()
        ed.resume()

        # End of interaction with editor.
        ed.end()

        if self.is_first_frame:
            ed.navigate_to_content(0.0)

        self.is_first_frame = False

        # imgui.show_metrics_window()

    def create_link_if_legal(
            self,
            line_pin_id_1: ed.PinId,
            line_pin_id_2: ed.PinId
    ):
        # QueryNewLink returns true if editor want to create new link between pins.
        #
        # Link can be created only for two valid pins, it is up to you to
        # validate if connection make sense. Editor is happy to make any.
        #
        # Link always goes from input to output. User may choose to drag
        # link from output pin or input pin. This determines which pin ids
        # are valid and which are not:
        #   * input valid, output invalid - user started to drag new link from input pin
        #   * input invalid, output valid - user started to drag new link from output pin
        #   * input valid, output valid   - user dragged link over other pin, can be validated

        if line_pin_id_1 and line_pin_id_2:  # both are valid, let's accept link
            pass
        else:
            return

        # must be one input, one output
        line_pin_id_1_is_input = self.is_input_pin(line_pin_id_1)
        if line_pin_id_1_is_input:
            if self.is_output_pin(line_pin_id_2):
                input_pin_id = line_pin_id_1
                output_pin_id = line_pin_id_2
            else:
                return
        else:  # line_pin_id_1 is output
            if self.is_input_pin(line_pin_id_2):
                input_pin_id = line_pin_id_2
                output_pin_id = line_pin_id_1
            else:
                return

        # must not have same link
        for link in self.links:
            if link.input_id == input_pin_id and link.output_id == output_pin_id:
                return

        # must be in different 2 nodes.
        input_node_id = None
        output_node_id = None
        for node in self.nodes:
            for pin in node.inputs:
                if pin == input_pin_id:
                    input_node_id = node.id
                    break
            for pin in node.outputs:
                if pin == output_pin_id:
                    output_node_id = node.id
                    break
        if input_node_id is None or output_node_id is None or input_node_id == output_node_id:
            return

        # ed.AcceptNewItem(): return true when user release mouse button.
        if ed.accept_new_item():
            # Since we accepted new link, lets add one to our list of links.
            link_info = LinkEditInfo(
                ed.LinkId(self.next_link_id), input_pin_id, output_pin_id
            )
            self.next_link_id += 1
            self.links.append(link_info)

            # Draw new link.
            ed.link(
                link_info.id,
                link_info.input_id,
                link_info.output_id,
            )

        # You may choose to reject connection between these nodes
        # by calling ed.RejectNewItem():. This will allow editor to give
        # visual feedback by changing link thickness and color.

    def is_input_pin(self, input_pin_id):
        for node in self.nodes:
            for pin in node.inputs:
                if pin == input_pin_id:
                    return True
        return False

    def is_output_pin(self, output_pin_id):
        for node in self.nodes:
            for pin in node.outputs:
                if pin == output_pin_id:
                    return True
        return False


@static(demo_node_editor=None)
def demo_gui():
    statics = demo_gui
    if statics.demo_node_editor is None:
        statics.demo_node_editor = DemoNodeEditor()
    statics.demo_node_editor.on_frame()


def main():
    this_dir = os.path.dirname(__file__)
    config = ed.Config()
    config.settings_file = this_dir + "/demo_node_editor_basic.json"
    from imgui_bundle import immapp

    immapp.run(
        demo_gui,
        with_node_editor_config=config,
        with_markdown=True,
        window_size=(800, 600),
    )


if __name__ == "__main__":
    main()
