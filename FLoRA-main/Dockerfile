FROM maven:3.9-eclipse-temurin-11 AS builder

WORKDIR /build

COPY pom.xml .
RUN mvn dependency:go-offline -B || true

COPY src ./src
RUN mvn clean package -DskipTests -B

FROM eclipse-temurin:11-jre

WORKDIR /app

COPY --from=builder /build/target/FLoRA_backend-2.6.1.jar /app/app.jar

EXPOSE 18080

ENTRYPOINT ["java", "-Xmx2g", "-Xms512m", "-jar", "/app/app.jar"]
