// Source of CHAT_CLASS in mc_supervisor.py, made like Refused.java.
package cubby;

import io.netty.channel.Channel;
import io.netty.channel.ChannelHandlerContext;
import io.netty.channel.ChannelOutboundHandlerAdapter;
import io.netty.channel.ChannelPromise;
import io.papermc.paper.network.ChannelInitializeListener;
import io.papermc.paper.network.ChannelInitializeListenerHolder;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import net.kyori.adventure.key.Key;

/**
 * Bedrock players and old games can't sign their chat, so the server must take messages without a signature. Minecraft
 * then shows everybody "Chat messages can't be verified" at each join. This leaves that message out.
 * The game refuses a chat message without a signature after that, so those go as a message of the server.
 */
final class ChatPopup implements ChannelInitializeListener {
    private static final String GAME = "net.minecraft.network.protocol.game.Clientbound";
    private final Class<?> login = Class.forName(GAME + "LoginPacket");
    private final Class<?> chat = Class.forName(GAME + "PlayerChatPacket");
    private final Class<?> text = Class.forName("net.minecraft.network.chat.Component");
    private final Constructor<?> system = Class.forName(GAME + "SystemChatPacket").getConstructor(text, boolean.class);

    private ChatPopup() throws ReflectiveOperationException {
        // All or nothing: without the popup, but with chat that the game refuses, is worse.
        login.getDeclaredField("enforcesSecureChat"); // since 1.20.5
        check("signature", Class.forName("net.minecraft.network.chat.MessageSignature"));
        check("unsignedContent", text);
        chat.getDeclaredField("body").getType().getDeclaredField("content");
        chat.getDeclaredField("chatType").getType().getMethod("decorate", text);
        text.getMethod("literal", String.class);
    }

    private void check(String name, Class<?> type) throws ReflectiveOperationException {
        Class<?> now = chat.getDeclaredField(name).getType();
        if (now != type && now != Optional.class) throw new NoSuchFieldException(name);
    }

    static void hide() throws ReflectiveOperationException {
        ChannelInitializeListenerHolder.addListener(Key.key("cubby", "chat"), new ChatPopup());
    }

    @Override
    public void afterInitChannel(Channel channel) {
        if (channel.pipeline().get("packet_handler") != null)
            channel.pipeline().addBefore("packet_handler", "cubby_chat", new Player());
    }

    private final class Player extends ChannelOutboundHandlerAdapter {
        private int left; // the game counts the chat messages, and leaves when a number is missing

        @Override
        public void write(ChannelHandlerContext context, Object packet, ChannelPromise promise) throws Exception {
            Object send = packet;
            try {
                if (packet.getClass() == login) {
                    left = 0;
                    send = with(packet, "enforcesSecureChat", true);
                } else if (packet.getClass() == chat) {
                    if (orNull(get(packet, "signature")) == null) {
                        send = system.newInstance(textOf(packet), false);
                        left++;
                    } else if (left > 0 && has(packet, "globalIndex")) {
                        send = with(packet, "globalIndex", (Integer) get(packet, "globalIndex") - left);
                    }
                }
            } catch (ReflectiveOperationException e) {
                send = packet;
            }
            super.write(context, send, promise);
        }
    }

    private Object textOf(Object packet) throws ReflectiveOperationException {
        Object words = orNull(get(packet, "unsignedContent"));
        if (words == null)
            words = text.getMethod("literal", String.class).invoke(null, get(get(packet, "body"), "content"));
        Object type = get(packet, "chatType");
        return type.getClass().getMethod("decorate", text).invoke(type, words);
    }

    /** Since Minecraft 26 what can be missing is an Optional. */
    private static Object orNull(Object value) {
        return value instanceof Optional ? ((Optional<?>) value).orElse(null) : value;
    }

    private static List<Field> parts(Class<?> packet) {
        List<Field> parts = new ArrayList<>();
        for (Field field : packet.getDeclaredFields())
            if (!Modifier.isStatic(field.getModifiers())) parts.add(field);
        return parts;
    }

    private static boolean has(Object packet, String name) {
        return parts(packet.getClass()).stream().anyMatch(field -> field.getName().equals(name));
    }

    private static Object get(Object packet, String name) throws ReflectiveOperationException {
        Field field = packet.getClass().getDeclaredField(name);
        field.setAccessible(true);
        return field.get(packet);
    }

    /** The same packet with one other value. */
    private static Object with(Object packet, String name, Object value) throws ReflectiveOperationException {
        List<Field> parts = parts(packet.getClass());
        Class<?>[] types = new Class<?>[parts.size()];
        Object[] values = new Object[parts.size()];
        for (int i = 0; i < types.length; i++) {
            types[i] = parts.get(i).getType();
            values[i] = parts.get(i).getName().equals(name) ? value : get(packet, parts.get(i).getName());
        }
        return packet.getClass().getConstructor(types).newInstance(values);
    }
}
