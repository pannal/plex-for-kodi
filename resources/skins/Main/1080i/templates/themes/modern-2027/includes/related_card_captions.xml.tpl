                            {% include "includes/card_title_label.xml.tpl" with y=369 & h=30 %}
                            {% if label2 %}<control type="label">
                                <scroll>{% if focus_list %}Control.HasFocus({{ focus_list }}){% else %}false{% endif %}</scroll>
                                <visible>!String.IsEmpty(ListItem.Label2)</visible>
                                <posx>0</posx>
                                <posy>{{ vscale(399) }}</posy>
                                <width>240</width>
                                <height>{{ vscale(30) }}</height>
                                <font>font10</font>
                                <align>center</align>
                                <textcolor>99FFFFFF</textcolor>
                                <label>$INFO[ListItem.Label2]</label>
                            </control>{% endif %}
                            {% if with_boundary %}{% include "includes/card_boundary.xml.tpl" %}{% endif %}
