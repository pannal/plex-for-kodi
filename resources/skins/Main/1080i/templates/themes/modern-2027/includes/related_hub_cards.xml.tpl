                {% if markers %}<!-- ITEM LAYOUT ########################################## -->{% endif %}
                <itemlayout width="272">
                    <control type="group">
                        {% if screen == "seasons" %}<!-- 5, not 15: nets a 3px rightward nudge against the list's own +13 clip-line
                             move above - see the season row's matching comment. -->{% elif screen == "episodes" %}<!-- 5, not 15: nets a 3px rightward nudge against the list's own +13 clip-line
                             move on Seasons - see that screen's season row. -->{% else %}<!-- 5, back to the old value - see the Roles row's own comment above. -->{% endif %}
                        <posx>5</posx>
                        <posy>{{ vscale(61) }}</posy>
                        {% include "includes/poster_card.xml.tpl" with gate="String.IsEmpty(ListItem.Property(is.more))" & captions="includes/related_card_captions.xml.tpl" & with_boundary=True %}
                        <!-- The card is hidden for the row's "See more" item (is.more -
                             pagination.RowMaxMixin); the pill shows in its place, as the hub rows'. -->
                        {% include "includes/hub_see_more_pill.xml.tpl" with hub_id=id & px=3 & py=158 %}
                    </control>
                </itemlayout>

                {% if markers %}<!-- FOCUSED LAYOUT ####################################### -->{% endif %}
                <focusedlayout width="272">
                    <control type="group">
                        {% if screen %}<!-- 5, not 15 - see the matching itemlayout's own comment above. -->{% endif %}
                        <posx>5</posx>
                        <posy>{{ vscale(61) }}</posy>
                        <control type="group">
                            <visible>String.IsEmpty(ListItem.Property(is.more))</visible>
                            <animation effect="zoom" start="100" end="104" time="100" center="3,{{ vscale(183) }}" reversible="false">Focus</animation>
                            <animation effect="zoom" start="104" end="100" time="100" center="3,{{ vscale(183) }}" reversible="false">UnFocus</animation>
                            <posx>0</posx>
                            <posy>0</posy>
                            {% include "includes/poster_card.xml.tpl" with captions="includes/related_card_captions.xml.tpl" & focus_list=id & ungated_note=True & with_boundary=False %}
                            <control type="image">
                                <visible>Control.HasFocus({{ id }})</visible>
                                <posx>3</posx>
                                <posy>0</posy>
                                <width>240</width>
                                <height>{{ vscale(366) }}</height>
                                <texture>script.plex/masks/ring-mask-poster.png</texture>
                                <colordiffuse>FFE9A20D</colordiffuse>
                            </control>
                            {% include "includes/card_boundary.xml.tpl" %}
                        </control>
                        <!-- The card is hidden for the row's "See more" item (is.more -
                             pagination.RowMaxMixin); the pill shows in its place, as the hub rows'. -->
                        {% include "includes/hub_see_more_pill.xml.tpl" with hub_id=id & px=3 & py=158 & focused=True %}
                    </control>
                </focusedlayout>
