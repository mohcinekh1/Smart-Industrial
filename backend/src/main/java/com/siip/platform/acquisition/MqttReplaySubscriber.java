package com.siip.platform.acquisition;

import org.eclipse.paho.client.mqttv3.IMqttDeliveryToken;
import org.eclipse.paho.client.mqttv3.MqttCallbackExtended;
import org.eclipse.paho.client.mqttv3.MqttClient;
import org.eclipse.paho.client.mqttv3.MqttConnectOptions;
import org.eclipse.paho.client.mqttv3.MqttMessage;
import org.eclipse.paho.client.mqttv3.persist.MemoryPersistence;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.DisposableBean;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Component;

/** Explicitly local test client, not an industrial MQTT deployment. */
@Component
@Profile("mqtt-local")
public class MqttReplaySubscriber implements ApplicationRunner, DisposableBean {
    private static final Logger LOG=LoggerFactory.getLogger(MqttReplaySubscriber.class);
    private final MqttReplayAdmission admission;
    private final String username, password;
    private MqttClient client;
    public MqttReplaySubscriber(MqttReplayAdmission admission, @Value("${siip.mqtt.username}") String username,
                                @Value("${siip.mqtt.password}") String password) {
        this.admission=admission; this.username=username; this.password=password;
    }
    @Override public void run(ApplicationArguments args) throws Exception {
        admission.verifyFixture();
        client=new MqttClient("tcp://127.0.0.1:1883","siip-local-pvdaq-ingestion",new MemoryPersistence());
        client.setManualAcks(true);
        client.setCallback(new MqttCallbackExtended() {
            @Override public void connectComplete(boolean reconnect,String uri) {
                try { client.subscribe(admission.topic(),1); LOG.info("MQTT local subscribed, reconnect={}",reconnect); }
                catch (Exception ex) { LOG.error("MQTT subscription failed",ex); }
            }
            @Override public void connectionLost(Throwable cause) { LOG.warn("MQTT connection lost: {}",cause.getClass().getSimpleName()); }
            @Override public void deliveryComplete(IMqttDeliveryToken token) { }
            @Override public void messageArrived(String topic,MqttMessage message) throws Exception {
                String outcome=admission.accept(topic,message.getPayload(),message.getQos(),message.isRetained());
                client.messageArrivedComplete(message.getId(),message.getQos());
                LOG.info("MQTT replay outcome={}",outcome);
            }
        });
        MqttConnectOptions options=new MqttConnectOptions();
        options.setUserName(username); options.setPassword(password.toCharArray());
        options.setCleanSession(false); options.setAutomaticReconnect(true); options.setConnectionTimeout(10);
        client.connect(options);
    }
    @Override public void destroy() throws Exception { if (client!=null) { if (client.isConnected()) client.disconnect(); client.close(); } }
}
