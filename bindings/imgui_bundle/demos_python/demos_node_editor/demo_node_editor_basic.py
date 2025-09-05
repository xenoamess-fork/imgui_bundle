# Adapted from
# https://github.com/thedmd/imgui-node-editor/blob/master/examples/basic-interaction-example/basic-interaction-example.cpp
from __future__ import annotations

from operator import truediv
from typing import List
from dataclasses import dataclass
from imgui_bundle import (
    imgui,
    imgui_node_editor as ed, ImVec2Like, ImColor,
)
from imgui_bundle.immapp import static, run_anon_block
from imgui_bundle import imgui_color_text_edit, imgui_md

TextEditor = imgui_color_text_edit.TextEditor

ImU32 = int

import os

# Fallback for __file__ in Pyodide
if '__file__' not in globals():
    __file__ = os.getcwd() + '/script.py'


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
class NodeInfo:
    id: ed.NodeId
    inputs: List[ed.PinId]
    outputs: List[ed.PinId]

    def __init__(
            self,
            id: ed.NodeId,
            inputs: List[ed.PinId],
            outputs: List[ed.PinId]
    ):
        self.id = id
        self.inputs = inputs
        self.outputs = outputs


@dataclass
class LinkInfo:
    id: ed.LinkId
    input_id: ed.PinId
    output_id: ed.PinId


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


class NodeEditorContext:
    node_id: ed.NodeId

class DemoNodeEditor:
    # Struct to hold basic information about connection between
    # pins. Note that connection (aka. link) has its own ID.
    # This is useful later with dealing with selections, deletion
    # or other operations.

    # Flag set for first frame only, some action need to be executed once.
    is_first_frame: bool = True
    # List of live links. It is dynamic unless you want to create read-only view over nodes.
    links: List[LinkInfo]
    # Counter to help generate link ids. In real application this will probably
    # be based on pointers to user data structure.
    next_link_id: int = 100

    # List of live links. It is dynamic unless you want to create read-only view over nodes.
    nodes: List[NodeInfo]
    # Counter to help generate link ids. In real application this will probably
    # be based on pointers to user data structure.
    next_node_id: int = 100

    context = NodeEditorContext()

    def __init__(self):
        self.links = []
        self.nodes = []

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
        statics = self.on_frame
        if (imgui.button("Show Text Editor")):
            print("fuck you")

            if not hasattr(self, "editor"):
                self.editor = _prepare_text_editor()
            editor = self.editor

            imgui_md.render(
                """
        # ImGuiColorTextEdit
        [ImGuiColorTextEdit](https://github.com/BalazsJako/ImGuiColorTextEdit)  is a colorizing text editor for ImGui, able to colorize C, C++, hlsl, Sql, angel_script and lua code
            """
            )

            def show_palette_buttons():
                if imgui.small_button("Dark palette"):
                    editor.set_palette(TextEditor.PaletteId.dark)
                imgui.same_line()
                if imgui.small_button("Light palette"):
                    editor.set_palette(TextEditor.PaletteId.light)
                imgui.same_line()
                if imgui.small_button("Retro blue palette"):
                    editor.set_palette(TextEditor.PaletteId.retro_blue)
                imgui.same_line()
                if imgui.small_button("Mariana palette"):
                    editor.set_palette(TextEditor.PaletteId.mariana)

            show_palette_buttons()
            code_font = imgui_md.get_code_font()
            imgui.push_font(code_font.font, code_font.size)
            editor.render("Code")
            imgui.pop_font()

        if (imgui.button("Eval")):
            if hasattr(self, "text"):
                try:
                    answer = eval(self.text)
                    print("answer: ", answer)
                except Exception as e:
                    print("eval error: ", e)

        if (imgui.button("Add Node")):
            print("fuck you")

        ID.reset()
        # io = imgui.get_io()
        # imgui.text(f"FPS: {io.framerate}FPS")

        imgui.separator()

        # Start interaction with editor.
        ed.begin("My Editor", imgui.ImVec2(0.0, 0.0))

        #######################################################################
        # 1) Commit known data to editor
        #######################################################################
        # Submit Node A
        node_a_id = ed.NodeId(ID.next_id())
        node_a_input_pin_id = ed.PinId(ID.next_id())
        node_a_output_pin_id = ed.PinId(ID.next_id())

        if self.is_first_frame:
            ed.set_node_position(node_a_id, imgui.ImVec2(200, -300))

        ed.begin_node(node_a_id)

        @run_anon_block
        def _fill_node_a():  # This function emulates an anonymous block and
            imgui.text("Node A")  # will be evaluated right after its definition
            ed.begin_pin(node_a_input_pin_id, ed.PinKind.input)
            imgui.text("-> In")
            ed.end_pin()
            imgui.same_line()
            ed.begin_pin(node_a_output_pin_id, ed.PinKind.output)
            imgui.text("Out ->")
            ed.end_pin()

        ed.end_node()

        # Submit Node B
        node_b_id = ed.NodeId(ID.next_id())
        node_b_input_pin_id1 = ed.PinId(ID.next_id())
        node_b_input_pin_id2 = ed.PinId(ID.next_id())
        node_b_output_pin_id = ed.PinId(ID.next_id())

        if self.is_first_frame:
            ed.set_node_position(node_b_id, imgui.ImVec2(210, 60))
            self.nodes.append(
                NodeInfo(
                    node_a_id,
                    [node_a_input_pin_id],
                    [node_a_output_pin_id]
                )
            )
            self.nodes.append(
                NodeInfo(
                    node_b_id,
                    [
                        node_b_input_pin_id1,
                        node_b_input_pin_id2
                    ],
                    [node_b_output_pin_id]
                )
            )
        ed.begin_node(node_b_id)

        @run_anon_block
        def _fill_node_b():  # This function emulates an anonymous block and
            imgui.text("Node B")  # will be evaluated right after its definition
            ImGuiEx.begin_column()
            ed.begin_pin(node_b_input_pin_id1, ed.PinKind.input)
            imgui.text("-> In1")
            ed.end_pin()
            ed.begin_pin(node_b_input_pin_id2, ed.PinKind.input)
            imgui.text("-> In2")
            ed.end_pin()

            ImGuiEx.next_column()

            if not hasattr(self, "text"):
                self.text = "Hello, world!"
            _, self.text = imgui.input_text_multiline(
                label="",
                str=self.text,
                size=(300, 300)
            )

            ImGuiEx.next_column()
            ed.begin_pin(node_b_output_pin_id, ed.PinKind.output)
            imgui.text("Out ->")
            ed.end_pin()
            ImGuiEx.end_column()

        ed.end_node()

        # Submit Links
        for linkInfo in self.links:
            ed.link(linkInfo.id, linkInfo.input_id, linkInfo.output_id)

        #######################################################################
        # 2) Handle interactions
        #######################################################################
        # Handle creation action, returns true if editor want to create new object (node or link)
        if ed.begin_create():

            input_pin_id = ed.PinId()
            output_pin_id = ed.PinId()

            if ed.query_new_link(input_pin_id, output_pin_id):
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

                if input_pin_id and output_pin_id:  # both are valid, let's accept link
                    # ed.AcceptNewItem(): return true when user release mouse button.
                    if ed.accept_new_item():
                        # Since we accepted new link, lets add one to our list of links.
                        link_info = LinkInfo(
                            ed.LinkId(self.next_link_id), input_pin_id, output_pin_id
                        )
                        self.next_link_id += 1
                        self.links.append(link_info)

                        # Draw new link.
                        ed.link(
                            self.links[-1].id,
                            self.links[-1].input_id,
                            self.links[-1].output_id,
                        )

                    # You may choose to reject connection between these nodes
                    # by calling ed.RejectNewItem():. This will allow editor to give
                    # visual feedback by changing link thickness and color.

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
            self.context.node_id = context_node_id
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
                if n.id == self.context.node_id:
                    node = n
                    break
            imgui.text_unformatted("Node Context Menu")
            imgui.separator()
            if node:
                imgui.text(f"ID: {node.id}")
                imgui.text(f"Inputs: {len(node.inputs)}")
                imgui.text(f"Outputs: {len(node.outputs)}")
            else:
                imgui.text(f"Unknown node: {self.context.node_id}")
            imgui.separator()
            if imgui.menu_item("Delete", "", False)[0]:

                ed.delete_node(self.context.node_id)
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
                                LinkInfo(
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
